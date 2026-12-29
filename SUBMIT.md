# Hack-mas submission pack — Deadline Guardian

Status when written (28 Dec 2026): code built + tested locally.
**No Fly.io account, Sprite, deploy, or post exists yet.** Those need a live
browser/login session. Exact steps below; free-only stop-point marked.

## Verified rules (https://fly.io/hackmas/, read 28 Dec 2026)

- Personal agent on a **Sprite** + at least **1 Sprites connector**
  (key stays off the Sprite). Project built during Hack-mas.
- Share demo on X / Bluesky / LinkedIn / Reddit, tag **@flydotio**
  (video = bonus points, not score).
- Submit code link + demo link + 1–2 sentence description via the form
  linked on the page, **before midnight PST Friday 1 Jan 2027**
  = **2 Jan 2027 16:00 WITA** (guard target: 15:59 WITA).
- Prizes announced 4–7 Jan 2027 by email. Multiple projects allowed.
- Indonesia is not on the excluded-jurisdictions list.
- Compute: Free plan. Coding agents preinstalled but BYO model
  subscription — this project needs none (deterministic, stdlib only).

## Free-plan / card gate (https://fly.io/pricing + docs.fly.io/about/free-plan)

- New account: **$1 one-time credit, 7 days, no card required**, up to
  3 Sprites. Enough for this agent if it mostly sleeps.
- **STOP-POINT:** $5/month Free allowance requires adding a card; when
  credit runs out with a card on file the org moves to Developer and the
  whole month is billed. Do **not** add a card, buy credit, enable a
  managed/model connector, or accept any paid plan without the user's
  explicit approval of the amount. If signup itself demands a card before
  any Sprite can be created, stop and report — do not work around it.

## Exact live-browser steps (for the parent agent)

1. Sign up at fly.io with the user's approved email via the secure-login
   path; choose Free plan; **skip/decline every card, credit-purchase,
   Developer/Team upgrade prompt**. Screenshot/verify "$1 credit, no card".
2. Dashboard → organization → Sprites → create `deadline-guardian`
   (or CLI: `fly sprites create -o <org> deadline-guardian`).
3. Dashboard → organization → Connectors → Add connection → GitHub →
   OAuth consent with the user's GitHub (zesty-pika-87), minimal scopes.
   Grant access to the Sprite (name prefix `deadline-guardian`).
   Deny-by-default: no grant = 403, that is expected before this step.
4. Upload/clone this repo into the Sprite; create a GitHub repo for the
   code link if needed (public, no secrets — `.gitignore` covers local data
   edits only if desired; sample data is fictional/public).
5. In the Sprite: `sprite-env connectors find github` → set
   `GITHUB_GATEWAY_URL` (+ `GITHUB_REPO=<owner>/<repo>`), run
   `./start.sh`, register as Sprite service on port 8080, set URL public.
6. Verify live: demo URL loads; `/api/connector/status` shows
   `sprites-connector` + GitHub login; create a test issue containing
   `deadline: 2027-01-02T15:59:00+08:00` and confirm it appears ranked.
7. Record a short demo (screen capture of board + plan + connector status).
8. Post the share text below (user OK required before posting publicly),
   tag @flydotio, attach demo video/link.
9. Submit via the Google Form linked from https://fly.io/hackmas/
   ("send us a link to your code"): code link, demo link, description.
   Submit well before 2 Jan 2027 15:59 WITA; keep the confirmation.

## Share-post draft (not posted)

> I built Deadline Guardian for @flydotio Hack-mas 🎄
> A deterministic personal agent living on a Sprite that ranks my bounty &
> hackathon deadlines by urgency + reward density, plans my focus day, and
> syncs GitHub issues through a Sprites connector — so no token ever
> touches the Sprite. No model subscription, stdlib only.
> Demo: <SPRITE_URL> Code: <CODE_URL>

## Submission description (1–2 sentences)

Deadline Guardian is a deterministic personal agent on a Fly.io Sprite that
ranks bounty and hackathon deadlines by urgency and reward density, plans
your focus day, and syncs GitHub issues through a Sprites connector so no
token ever touches the Sprite.
