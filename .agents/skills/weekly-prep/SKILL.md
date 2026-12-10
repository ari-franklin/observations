---
name: weekly-prep
description: "Prepare a prospective weekly planning briefing (pre-IPM prep) for a team by combining roadmap intent, read-only Jira execution, accepted Observations, and optional outcome/analytics dashboards (e.g., KCPI, Adobe Analytics, Dynatrace, Google Analytics, Akamai). Recommends active priorities, pre-IPM decisions, and roadmap movements (Later -> Next -> Now -> Done/archive, Hold) without mutating the roadmap, Jira, or Observations Cards. Use for weekly prep, pre-IPM planning, next-week priority recommendations, or scheduled weekly planning runs."
compatibility: "Requires access to the team's live roadmap URL (or local JSON checkout), optional read-only Jira CLI/connector, canonical Observations Cards Google Sheet, and optional outcome/analytics dashboard or connector."
metadata:
  author: "observations"
  version: "1.0.0"
---

# Weekly Prep (Pre-IPM Planning Briefing)

Prepare a prospective, advisory weekly planning briefing for a team before pre-IPM. Combine roadmap intent, read-only Jira execution, accepted Observations, and optional outcome/KCPI signals without treating any single source as proof of another. Recommend priorities, decisions, and roadmap movements—never perform roadmap, Jira, or ledger mutations.

## Trigger and scope

- **Manual or scheduled:** Supports on-demand invocation (specify the target team, e.g., `site standards`, plus roadmap URL, Jira project key(s), and optional outcome dashboard URL) and recurring scheduled runs (e.g., Thursdays at 9:30 a.m. `America/Chicago`, one hour before pre-IPM).
- **Single-team focus:** Focus exclusively on the target team. Ignore evidence and context belonging to other teams unless it directly constrains a target-team decision, and explicitly label any such item as `External context`.
- **Distinct from Wednesday Weekly Observations:** Weekly Prep is prospective planning for discussion. The retrospective Wednesday briefing and stakeholder Drumbeat never inherit unapproved movement proposals from Weekly Prep.

## Required references

Read both references before collecting sources:

1. `references/source-contract.md` — source roles, freshness states, strict explicit Jira matching, bounded capacity review, screenshot-pause fallback, and continuity rules.
2. `references/briefing-contract.md` — roadmap semantics (`Later → Next → Now → Done/archive`, `Hold`), reasoning triggers, movement format, and decision-first layout.
3. `../../contracts/agent-runtime/package-contract.md` — shared run states (`complete`, `partial`, `blocked`).

## Workflow

1. **Resolve scope & continuity baseline:**
   - Compute the `America/Chicago` run timestamp (`python3 .agents/scripts/obs_preflight.py window --cadence daily` when local shell is available).
   - Locate the most recent completed `Weekly Prep` artifact for this team (in Drive folder `Observations/Weekly Prep/` or prior run history) as the comparison baseline.
   - Default window: after the prior completed artifact's timestamp through the current run. On the first run, establish a baseline and state that week-over-week comparison is unavailable. On a same-day rerun, update the existing artifact and state what changed.
2. **Read sources and assess freshness (`Fresh`, `Stale`, `Unavailable`, `Not comparable`):**
   - **Roadmap:** Read the configured live roadmap URL (or local checked-in JSON if configured). Capture visible card title, state, pillar, rationale, KPI, subtasks, explicit Jira links, and archive/icebox status. Do not infer hidden fields or timestamps.
   - **Outcome / KCPI dashboard (optional):** Read the configured dashboard URL, recording displayed reporting window and freshness. Keep distinct metrics (e.g., visually ready/page load, LCP, INP, CLS) separate; never infer causality from metric movement alone.
   - **Screenshot fallback:** If browser/fetch access to the roadmap or outcome dashboard fails or is incomplete, **pause before creating the briefing artifact** and ask the user to upload current screenshot(s) (requesting both in one concise prompt if both fail). Continue without screenshots only if the user explicitly asks for a partial briefing.
   - **Jira (read-only):** Limit strictly to the configured project key(s). Follow **only explicit Jira URLs or keys** shown on a roadmap card or accepted Observation—never match by title similarity, shared words, pillar, or timing. Inspect epic children only as needed to judge progress, blockers, or mixed completion. Run a bounded recent-updates query only to assess material capacity pressure.
   - **Accepted Observations:** Filter accepted team-scoped `Cards` and valid `Connections` via `python3 .agents/scripts/obs_ledger.py filter --team "<team>"` (or compact `Cards!A:G,Q:R` range reads when shell is unavailable). Open underlying Gemini Docs or local Zoom slices only to resolve a consequential gap, contradiction, or weak attribution. Exclude unapproved proposals and derived weekly prose.
3. **Normalize & reason:**
   - Separate facts, assumptions, recommendations, unverified relationships, outcome signals, and capacity pressure.
   - **Decompose** (`decompose-it`) *only* when a candidate is broad, mixed, tightly coupled, or needs a decision-ready next-week slice. Preserve durable `Later` containers.
   - **Prioritize** (`prioritize-it`) every run: outcomes before initiatives/bets. Return `ranked`, `conditional`, or `evidence-gapped`. Ordinarily recommend **3–5 active `Now` priorities** (never pad to 3 or silently add a 6th). A well-supported `Hold` is a successful result.
   - **Validate** (`validate-it`) *only* when a leading recommendation depends on conflicting evidence, weak causal logic, an unclear success signal, or a consequential assumption (`yellow` → conditional; `red`/`blocked` → pre-IPM decision/evidence question).
   - **Explain** (`explain-it`) for audience `self` preparing for team pre-IPM, tactical horizon—combining prioritization and explanation in a single pass when no validation conflict fires. Keep headlines plain-English and concise (**≤ 12 words**).
4. **Deliver the decision-first briefing & artifact:**
   - Follow the exact section order in `references/briefing-contract.md`:
     1. Source-status callout
     2. **Pre-IPM decisions and evidence questions** (top, expanded, scannable)
     3. **Recommended active priorities** (3–5 `Now` priorities + conditional next pull)
     4. **Proposed roadmap movements** (`Later → Next`, `Next → Now`, `Now → Done/archive`, `Hold`)
     5. **Dependencies, risks, and sequencing**
     6. **Supporting diagnostics** (bottom line & result type, captured snapshots, freshness & limitations, material capacity pressure, Drumbeat/stakeholder watch items, evidence/confidence/assumptions/contradictions/what would change the view)
     7. **Source roster and next-comparison baseline**
   - When Drive/Docs write access is available, create or update one canonical Google Doc `Weekly Prep — YYYY-MM-DD: [plain-English priority call]` inside `Observations/Weekly Prep/`.
   - Validate any outgoing `run-receipt` and optional `drumbeat-watch` signal via `python3 .agents/scripts/obs_validate.py` (when local shell is available).

## Authority boundary

- **Only permitted automatic write:** Creating or updating the single `Weekly Prep` briefing Doc for the run date.
- **Strictly prohibited:** Never modify the roadmap, Jira, `Observations Cards`, `Connections`, meeting notes, KCPI dashboards, Drumbeat drafts, or `Settings`.
