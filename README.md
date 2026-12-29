# 🎄 Deadline Guardian — Fly.io Hack-mas 2026

A deterministic personal agent that guards bounty & hackathon deadlines.
It ranks everything you are chasing by urgency and reward density, builds
today's focus plan, and syncs deadline-bearing GitHub issues through a
**Sprites connector** — so the GitHub credential never enters the Sprite.

Built during Hack-mas (26 Dec 2026 – 1 Jan 2027) for the two hard rules on
<https://fly.io/hackmas/>:

1. **Runs on a Sprite** (Fly.io's hardware-isolated Linux computer for agents).
2. **Uses at least one Sprites connector** (GitHub, OAuth; key stays in the
   Fly.io organization, calls go through the Sprites gateway).

No model subscription, no paid API, no dependencies: Python 3.11+ stdlib only.
The agent logic is fully deterministic and unit-tested, so it behaves the
same on your laptop and on the Sprite.

## What it does

- **Ranked deadline board** with live countdowns (WITA-first, UTC-correct),
  urgency tiers (`critical <6h`, `urgent <24h`, `soon <72h`, `calm`, `overdue`).
- **Deterministic priority score**: urgency tier + approach pull +
  `log10(reward)` + reward-per-effort density, with a penalty when the
  effort cannot physically fit before the deadline at 8 focus hours/day.
- **Daily plan**: greedy allocation of an 8-hour focus budget in score
  order; overdue items are explicitly dropped, the rest deferred.
- **GitHub connector sync** (read-only): open issues in `GITHUB_REPO`
  containing `deadline: <ISO-8601>` (optional `reward: $…`, `effort: Nh`)
  become guarded bounties. Without a connector it runs in honest local
  mode and says so — it never fakes a connector call.
- **Add-a-bounty form** + JSON API (`/api/bounties`, `/api/plan`,
  `/api/connector/status`, `/api/health`).

## Run locally

```bash
python3 app.py --check     # ranked bounties + connector status (JSON)
python3 app.py --plan      # today's deterministic plan (JSON)
python3 app.py --serve     # web demo on http://localhost:8080
python3 -m unittest discover -s tests -v
```

## Run on a Sprite (free path)

Fly.io pricing (checked 28 Dec 2026): every new account starts on the Free
plan with **$1 of one-time credit for 7 days, no credit card required**
(up to 3 Sprites). The $5/month Free allowance starts only after adding a
card — this project is designed to fit the no-card $1 window: it sleeps
when idle and does tiny deterministic work. **Stop and reconsider before
adding any card or buying credit.**

1. Sign up at <https://fly.io> (Free plan, no card) and install the CLI:
   `curl -L https://fly.io/install.sh | sh`, then `fly auth login`.
2. Create the Sprite:
   `fly sprites create -o <your-org> deadline-guardian`
3. Add the GitHub connector in the dashboard: open your organization →
   **Connectors** → **Add connection** → **GitHub** → approve the OAuth
   consent (read-only scopes are enough). Then open the connector and grant
   access to this Sprite (name prefix `deadline-guardian`, labels, or
   allow-all). New connectors are deny-by-default: until you grant access,
   gateway calls return `403`.
4. Inside the Sprite, find the gateway URL
   (`sprite-env connectors find github` on Sprites 2, or the connector
   detail page). It looks like
   `http://sprite.internal/v1/gateway/github/<connection_id>` (Sprites 2) or
   `https://api.sprites.dev/v1/gateway/github/<connection_id>` (Sprites 1).
5. Copy this project into the Sprite, then run it as a service with:
   `GITHUB_GATEWAY_URL=<gateway-url> GITHUB_REPO=<owner/repo> PORT=8080 python3 app.py --serve`
   (register it with the Sprite services tooling shown in the dashboard /
   `fly sprites --help`, and set the Sprite URL to public for the demo).
6. Verify from inside the Sprite: `curl -s localhost:8080/api/connector/status`
   should report `mode: sprites-connector` and your GitHub login, with
   **no Authorization header sent and no token on disk**.

## How the connector call works

```
Sprite (this agent) ──GET gateway/github/<id>/repos/<owner>/<repo>/issues──▶
Sprites gateway (authenticates Sprite identity, checks access policy,
attaches stored OAuth credential) ──▶ api.github.com
```

The agent only knows the gateway URL and connection id. Prompt injection,
a rogue dependency, or a leaked disk image cannot exfiltrate a token that
was never there.

## Submission checklist (Hack-mas)

- [ ] Agent live on a Sprite at a public HTTPS URL
- [ ] GitHub connector granted to that Sprite; `/api/connector/status` green
- [ ] Share post on X / Bluesky / LinkedIn / Reddit with a short demo,
      tagging **@flydotio**
- [ ] Submit code link + demo link + 1–2 sentence description via the form
      on <https://fly.io/hackmas/> **before midnight PST, Friday 1 Jan 2027**
      (= 2 Jan 2027 16:00 WITA; guard target 15:59 WITA)

One-sentence description: “Deadline Guardian is a deterministic personal
agent on a Fly.io Sprite that ranks bounty and hackathon deadlines by
urgency and reward density, plans your focus day, and syncs GitHub issues
through a Sprites connector so no token ever touches the Sprite.”

## Layout

```
app.py               agent logic + web demo + CLI (stdlib only)
data/bounties.json   sample deadlines (marked as samples)
tests/test_app.py    unit tests (scoring, tiers, connector parser, honesty)
SUBMIT.md            share-post draft + exact browser steps + card stop-point
start.sh             one-line launcher for the Sprite service
```
