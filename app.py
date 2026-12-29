#!/usr/bin/env python3
"""
Deadline Guardian — a deterministic personal agent for bounty/hackathon deadlines.

Built for Fly.io Hack-mas 2026 (26 Dec 2026 - 1 Jan 2027).
Runs on a Sprite, uses a Sprites connector (GitHub) when configured.
No model subscription, no API key on the Sprite, stdlib only.

Connector contract (Fly.io docs, docs.fly.io/sprites/concepts/connectors):
  Sprites 2 gateway: http://sprite.internal/v1/gateway/<provider>/<connection_id>/<path>
  Sprites 1 gateway: https://api.sprites.dev/v1/gateway/<provider>/<connection_id>/<path>
  No Authorization header: the gateway authenticates the Sprite identity,
  checks the deny-by-default access policy, and attaches the stored credential.
  The raw token never enters the Sprite.

Set GITHUB_GATEWAY_URL to e.g.
  http://sprite.internal/v1/gateway/github/<connection_id>
and optionally GITHUB_REPO=owner/repo to sync open issues whose body/title
contains `deadline: 2027-01-02T16:00:00+08:00`.
Without it the agent runs in honest local mode and says so — it never fakes
a connector call.
"""
from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
DATA_FILE = Path(os.environ.get("BOUNTIES_FILE", ROOT / "data" / "bounties.json"))
WITA = timezone(timedelta(hours=8), name="WITA")

DEADLINE_RE = re.compile(r"deadline:\s*([0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9:+-]+Z?)", re.I)


# ---------------------------------------------------------------- core logic
@dataclass
class Bounty:
    name: str
    deadline: datetime
    reward_usd: float = 0.0
    effort_hours: float = 4.0
    source: str = "local"
    url: str = ""
    notes: str = ""

    def to_dict(self, now: datetime) -> dict:
        return {
            "name": self.name,
            "deadline": self.deadline.isoformat(),
            "deadline_wita": self.deadline.astimezone(WITA).strftime("%d %b %Y %H:%M WITA"),
            "reward_usd": self.reward_usd,
            "effort_hours": self.effort_hours,
            "source": self.source,
            "url": self.url,
            "notes": self.notes,
            "hours_left": round(hours_left(self.deadline, now), 2),
            "urgency": urgency(self.deadline, now),
            "score": round(priority_score(self, now), 2),
        }


def parse_deadline(value: str) -> datetime:
    """Parse an ISO-8601 deadline; naive values are treated as WITA (UTC+8)."""
    text = value.strip().replace("Z", "+00:00").replace(" ", "T", 1)
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=WITA)
    return dt


def hours_left(deadline: datetime, now: datetime) -> float:
    return (deadline - now).total_seconds() / 3600.0


def urgency(deadline: datetime, now: datetime) -> str:
    h = hours_left(deadline, now)
    if h < 0:
        return "overdue"
    if h < 6:
        return "critical"
    if h < 24:
        return "urgent"
    if h < 72:
        return "soon"
    return "calm"


def priority_score(b: Bounty, now: datetime) -> float:
    """Deterministic score: urgency dominates, then reward density.

    score = urgency_points + log10(reward+1)*10 + reward_per_effort capped.
    Overdue items score below everything still alive.
    """
    h = hours_left(b.deadline, now)
    if h < 0:
        return -100.0 + max(h, -100.0) / 10.0
    if h < 6:
        points = 100.0
    elif h < 24:
        points = 85.0
    elif h < 72:
        points = 65.0
    elif h < 96:
        points = 45.0
    elif h < 168:
        points = 30.0
    else:
        points = 15.0
    # Smoother pull as the deadline approaches inside a tier.
    points += max(0.0, 30.0 - h / 8.0)
    points += math.log10(max(b.reward_usd, 0.0) + 1.0) * 10.0
    effort = max(b.effort_hours, 0.25)
    points += min(b.reward_usd / effort / 50.0, 20.0)
    # Cannot finish in time at a sane 8 focused hours/day -> flag via penalty.
    if b.effort_hours > max(h, 0.0) * (8.0 / 24.0) and h < 72:
        points -= 25.0
    return points


def rank(bounties: list[Bounty], now: datetime) -> list[Bounty]:
    return sorted(bounties, key=lambda b: (-priority_score(b, now), b.deadline, b.name))


def daily_plan(bounties: list[Bounty], now: datetime, focus_hours: float = 8.0) -> list[dict]:
    """Greedy deterministic plan: highest score first, capped by focus budget
    and by effort still needed. Overdue items are listed as dropped."""
    plan, budget = [], focus_hours
    for b in rank(bounties, now):
        u = urgency(b.deadline, now)
        if u == "overdue":
            plan.append({"name": b.name, "action": "drop (overdue)", "hours": 0.0,
                         "urgency": u, "deadline_wita": b.to_dict(now)["deadline_wita"]})
            continue
        if budget <= 0:
            plan.append({"name": b.name, "action": "defer (focus budget full)", "hours": 0.0,
                         "urgency": u, "deadline_wita": b.to_dict(now)["deadline_wita"]})
            continue
        block = round(min(b.effort_hours, budget), 2)
        budget -= block
        plan.append({"name": b.name, "action": f"work {block:g}h block", "hours": block,
                     "urgency": u, "deadline_wita": b.to_dict(now)["deadline_wita"]})
    return plan


def load_bounties(path: Path = DATA_FILE) -> list[Bounty]:
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for item in raw:
        out.append(Bounty(
            name=str(item["name"]),
            deadline=parse_deadline(str(item["deadline"])),
            reward_usd=float(item.get("reward_usd", 0)),
            effort_hours=float(item.get("effort_hours", 4)),
            source=str(item.get("source", "local")),
            url=str(item.get("url", "")),
            notes=str(item.get("notes", "")),
        ))
    return out


def save_bounties(bounties: list[Bounty], path: Path = DATA_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = [{
        "name": b.name, "deadline": b.deadline.isoformat(),
        "reward_usd": b.reward_usd, "effort_hours": b.effort_hours,
        "source": b.source, "url": b.url, "notes": b.notes,
    } for b in bounties]
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# ------------------------------------------------------------- connector sync
def connector_status() -> dict:
    gateway = os.environ.get("GITHUB_GATEWAY_URL", "").rstrip("/")
    return {
        "provider": "github",
        "configured": bool(gateway),
        "gateway_url": gateway or None,
        "repo": os.environ.get("GITHUB_REPO") or None,
        "mode": "sprites-connector" if gateway else "local (connector not configured)",
        "key_on_sprite": False,
        "note": ("Calls go through the Sprites gateway with no Authorization "
                 "header; the credential stays in the Fly.io organization."
                 if gateway else
                 "Set GITHUB_GATEWAY_URL from the connector detail page / "
                 "`sprite-env connectors find github` inside the Sprite."),
    }


def gateway_get(path: str, timeout: float = 10.0) -> object:
    """GET through the Sprites connector gateway. No auth header by design."""
    gateway = os.environ.get("GITHUB_GATEWAY_URL", "").rstrip("/")
    if not gateway:
        raise RuntimeError("GITHUB_GATEWAY_URL not set")
    req = urllib.request.Request(
        gateway + "/" + path.lstrip("/"),
        headers={"Accept": "application/vnd.github+json",
                 "User-Agent": "deadline-guardian-hackmas"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - gateway URL is operator-configured
        return json.loads(resp.read().decode("utf-8"))


def bounties_from_issues(issues: list[dict]) -> list[Bounty]:
    """Pure parser: open GitHub issues carrying `deadline: <ISO>` become bounties."""
    out = []
    for issue in issues:
        if "pull_request" in issue:  # GitHub issues API also returns PRs
            continue
        text = f"{issue.get('title','')}\n{issue.get('body') or ''}"
        m = DEADLINE_RE.search(text)
        if not m:
            continue
        try:
            deadline = parse_deadline(m.group(1))
        except ValueError:
            continue
        reward_m = re.search(r"reward:\s*\$?([0-9][0-9,]*)", text, re.I)
        effort_m = re.search(r"effort:\s*([0-9.]+)\s*h", text, re.I)
        out.append(Bounty(
            name=str(issue.get("title", "untitled")).strip(),
            deadline=deadline,
            reward_usd=float(reward_m.group(1).replace(",", "")) if reward_m else 0.0,
            effort_hours=float(effort_m.group(1)) if effort_m else 4.0,
            source="github-connector",
            url=str(issue.get("html_url", "")),
            notes=f"GitHub issue #{issue.get('number')}",
        ))
    return out


def sync_from_connector() -> tuple[list[Bounty], dict]:
    """Read-only sync. Returns ([], status-with-error) instead of faking data."""
    status = connector_status()
    if not status["configured"]:
        return [], status
    try:
        me = gateway_get("/user")
        status["github_login"] = me.get("login") if isinstance(me, dict) else None
        repo = os.environ.get("GITHUB_REPO", "")
        if repo:
            issues = gateway_get(f"/repos/{repo}/issues?state=open&per_page=50")
            found = bounties_from_issues(issues if isinstance(issues, list) else [])
            status["synced"] = len(found)
            return found, status
        status["synced"] = 0
        status["note"] = "Connector reachable (/user OK). Set GITHUB_REPO=owner/repo to sync deadline issues."
        return [], status
    except (urllib.error.URLError, RuntimeError, ValueError) as exc:
        status["error"] = f"{type(exc).__name__}: {exc}"
        status["synced"] = 0
        return [], status


# ------------------------------------------------------------------- web demo
CSS = """
body{font-family:system-ui,sans-serif;margin:0;background:#0b2e1f;color:#f4f1e6}
header{padding:28px 20px 8px;max-width:960px;margin:auto}
h1{margin:0;font-size:34px} .sub{color:#cfe3d4}
main{max-width:960px;margin:auto;padding:16px 20px 40px}
.card{background:#123c29;border:1px solid #2b6a4a;border-radius:14px;padding:16px;margin:12px 0}
.badge{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12px;font-weight:700}
.critical{background:#c0392b;color:#fff}.urgent{background:#e67e22;color:#fff}
.soon{background:#f1c40f;color:#222}.calm{background:#27ae60;color:#fff}
.overdue{background:#555;color:#fff}
table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #2b6a4a;text-align:left}
input,button{padding:9px;border-radius:8px;border:1px solid #2b6a4a;margin:4px 4px 4px 0}
button{background:#c0392b;color:#fff;font-weight:700;cursor:pointer}
code{background:#081f15;padding:2px 6px;border-radius:6px}
a{color:#ffd166}
"""


def render_home(now: datetime) -> str:
    local = load_bounties()
    synced, status = sync_from_connector()
    all_b = rank(local + synced, now)
    rows = "".join(
        f"<tr><td>{html.escape(b.name)}<br><small>{html.escape(b.source)}"
        f"{' · ' + html.escape(b.notes) if b.notes else ''}</small></td>"
        f"<td>{b.to_dict(now)['deadline_wita']}<br><small data-deadline='{b.deadline.isoformat()}'></small></td>"
        f"<td>${b.reward_usd:,.0f}</td><td>{b.effort_hours:g}h</td>"
        f"<td><span class='badge {urgency(b.deadline, now)}'>{urgency(b.deadline, now)}</span></td>"
        f"<td>{priority_score(b, now):.1f}</td></tr>"
        for b in all_b
    ) or "<tr><td colspan='6'>No bounties yet. Add one below.</td></tr>"
    plan = "".join(
        f"<li><b>{html.escape(p['name'])}</b> — {html.escape(p['action'])} "
        f"({p['urgency']}, due {p['deadline_wita']})</li>"
        for p in daily_plan(all_b, now)
    )
    conn = (f"GitHub connector via Sprites gateway: <code>{html.escape(status['gateway_url'])}</code>"
            if status["configured"] else
            "Local mode — Sprites connector not configured yet (no fake calls are made).")
    if status.get("error"):
        conn += f"<br>Connector error: <code>{html.escape(status['error'])}</code>"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Deadline Guardian — Hack-mas 2026</title><style>{CSS}</style></head><body>
<header><h1>🎄 Deadline Guardian</h1>
<p class="sub">A deterministic personal agent that guards bounty &amp; hackathon deadlines.
Built for Fly.io Hack-mas 2026: runs on a Sprite, reads GitHub through a Sprites
connector (the key never enters the Sprite), no model subscription needed.</p></header>
<main>
<div class="card"><h2>Connector</h2><p>{conn}</p>
<p><small>Mode: {html.escape(status['mode'])} · key on Sprite: never ·
API: <a href="/api/bounties">/api/bounties</a> · <a href="/api/plan">/api/plan</a> ·
<a href="/api/connector/status">/api/connector/status</a></small></p></div>
<div class="card"><h2>Ranked deadlines</h2><table>
<tr><th>Bounty</th><th>Deadline</th><th>Reward</th><th>Effort</th><th>Urgency</th><th>Score</th></tr>
{rows}</table></div>
<div class="card"><h2>Today's deterministic plan (8 focus hours)</h2><ol>{plan}</ol></div>
<div class="card"><h2>Add a bounty</h2>
<form method="post" action="/add">
<input name="name" placeholder="Name" required size="28">
<input name="deadline" placeholder="2027-01-02T15:59+08:00" required size="24">
<input name="reward_usd" placeholder="Reward USD" type="number" min="0" step="any" size="10">
<input name="effort_hours" placeholder="Effort h" type="number" min="0.25" step="any" size="8">
<button type="submit">Guard it</button></form>
<p><small>Naive deadlines are read as WITA (UTC+8). Sample rows are marked as samples.</small></p></div>
</main><script>
document.querySelectorAll('[data-deadline]').forEach(el=>{{
 const tick=()=>{{let s=(new Date(el.dataset.deadline)-Date.now())/1000;
  el.textContent=s<0?'overdue':Math.floor(s/3600)+'h '+Math.floor(s%3600/60)+'m left';}};
 tick();setInterval(tick,30000);}});
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, body: bytes, ctype: str, code: int = 200) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj: object, code: int = 200) -> None:
        self._send(json.dumps(obj, indent=2).encode(), "application/json", code)

    def do_GET(self) -> None:  # noqa: N802
        now = datetime.now(timezone.utc)
        path = urlparse(self.path).path
        if path == "/":
            self._send(render_home(now).encode(), "text/html; charset=utf-8")
        elif path == "/api/health":
            self._json({"ok": True, "agent": "deadline-guardian", "time_utc": now.isoformat()})
        elif path == "/api/bounties":
            synced, status = sync_from_connector()
            items = rank(load_bounties() + synced, now)
            self._json({"now_wita": now.astimezone(WITA).isoformat(),
                        "connector": status,
                        "bounties": [b.to_dict(now) for b in items]})
        elif path == "/api/plan":
            synced, _ = sync_from_connector()
            self._json({"plan": daily_plan(load_bounties() + synced, now)})
        elif path == "/api/connector/status":
            _, status = sync_from_connector()
            self._json(status)
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        if urlparse(self.path).path != "/add":
            self._json({"error": "not found"}, 404)
            return
        length = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        try:
            bounty = Bounty(
                name=form["name"][0].strip(),
                deadline=parse_deadline(form["deadline"][0]),
                reward_usd=float(form.get("reward_usd", ["0"])[0] or 0),
                effort_hours=float(form.get("effort_hours", ["4"])[0] or 4),
            )
            if not bounty.name:
                raise ValueError("name required")
        except (KeyError, ValueError) as exc:
            self._send(f"Bad input: {html.escape(str(exc))}".encode(), "text/plain", 400)
            return
        items = load_bounties()
        items.append(bounty)
        save_bounties(items)
        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()

    def log_message(self, *args: object) -> None:
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deadline Guardian (Hack-mas 2026)")
    parser.add_argument("--serve", action="store_true", help="serve the web demo")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--plan", action="store_true", help="print today's plan as JSON")
    parser.add_argument("--check", action="store_true", help="print ranked bounties + connector status")
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)
    if args.serve:
        print(f"Deadline Guardian on http://{args.host}:{args.port} "
              f"(connector: {connector_status()['mode']})", flush=True)
        ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
        return 0
    synced, status = sync_from_connector()
    items = rank(load_bounties() + synced, now)
    if args.plan:
        print(json.dumps(daily_plan(items, now), indent=2))
    else:  # default / --check
        print(json.dumps({"connector": status,
                          "bounties": [b.to_dict(now) for b in items]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
