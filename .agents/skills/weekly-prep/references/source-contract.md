# Weekly Prep Source Contract

## Source roles

| Source | What it tells us |
| --- | --- |
| Roadmap | What the team intends to do, sequencing, priorities, and expected outcomes |
| Jira | Execution detail and recorded delivery activity |
| Observations | What people actually said, decided, learned, or encountered |
| Outcome / KCPI dashboard | Whether customer-facing outcomes moved |

Preserve these boundaries. A roadmap state is not proof of delivery. Jira activity is not proof of customer impact. Observations context does not replace execution records. Outcome movement does not prove causality by itself.

## Comparison window and continuity

- Default start: completion timestamp of the most recent completed `Weekly Prep` artifact for this team.
- Default end: current run timestamp (`America/Chicago`).
- First run: establish a baseline and state that week-over-week comparison is unavailable.
- A partial or failed prior artifact may provide context but is never the authoritative comparison baseline.
- Same-day rerun: update the existing artifact and state what changed since the earlier run.

## Roadmap

- Read the team's configured live roadmap URL (e.g., `https://roadmaps-7958ff.gitlab.io/?edit=1`) or checked-in roadmap JSON when a local repo path is configured.
- Capture visible card title, state (`Later`, `Next`, `Now`, `Done`), pillar, rationale, KPI, subtasks, explicit Jira links, and archive/icebox state.
- Compare against the roadmap snapshot recorded in the most recent completed Weekly Prep artifact.
- Never infer hidden IDs, fields, timestamps, or movement that the source does not expose.
- **Pause-for-screenshot fallback:** If browser/fetch access fails or renders incompletely, pause and ask the user to upload a current screenshot before creating or updating the Weekly Prep artifact. Continue without it only if the user explicitly requests a partial briefing.

## Jira (read-only)

- Limit queries strictly to the team's configured project key(s) (e.g., `PROJ`).
- Never create, update, comment on, transition, assign, or otherwise mutate Jira.
- **Strict explicit matching:** Follow only explicit Jira URLs or `<PROJECT>-<number>` keys shown on a roadmap card or in an authoritative accepted Observation. Never match roadmap cards to Jira by title similarity, shared words, timing, pillar, or apparent intent. Unlinked plausible matches must be labeled `Unverified`.
- **Epics:** When an explicitly linked item is an epic, inspect only the relevant children needed to judge progress, blockers, mixed completion, or release readiness.
- **Bounded capacity pressure:** Query recently updated issues in the comparison window (`key,status,summary`) solely to identify material capacity pressure (incidents, release-critical chores, blocking bugs). Summarize pressure; never dump the backlog or auto-promote routine work to the roadmap.

## Observations and meetings

- Source from the canonical `Observations Cards` Google Sheet using `python3 .agents/scripts/obs_ledger.py filter --team "<team>"` (or compact `Cards!A:G,Q:R` reads when local shell is unavailable).
- Include only accepted Cards whose `Team` matches the target team and valid directed `Connections` whose endpoints resolve to accepted Cards.
- Ignore other-team evidence unless it is a direct, explicit dependency constraining this team; label it `External context`.
- Open underlying Gemini meeting-note Docs or local Zoom slices only to resolve a consequential gap, contradiction, weak attribution, or high-impact claim.
- Treat summaries, notes, and transcripts from the same meeting as correlated representations—never independent corroboration.
- Exclude unapproved proposals and derived weekly summary prose as primary evidence.

## Outcome / Analytics dashboard or connector (optional)

- Read the team's configured outcome/analytics source when enabled (for example a live dashboard URL such as KCPI, or a future read-only connector to Adobe Analytics, Dynatrace, Google Analytics, or Akamai), recording its displayed reporting window and freshness.
- Keep distinct metrics separate (for example visually ready/page load, LCP, INP, CLS, conversion, or error rates). Do not infer causality from metric movement alone.
- **Pause-for-screenshot fallback:** If browser/connector access fails or is incomplete, pause and ask the user for a current screenshot (batching with the roadmap screenshot request in one prompt if both failed). After receiving user-provided screenshots, label them `User-provided snapshot`, record visible dates/context, and note any details not exposed in the image. If a team has no outcome/analytics source configured yet, mark it `Not configured` and proceed cleanly.
