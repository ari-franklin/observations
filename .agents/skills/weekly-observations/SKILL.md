---
name: weekly-observations
description: "Run the scheduled or manual weekly Observations evidence capture, workstream Pulse logging, proposals, and executive briefing from the rolling 7-day window of Gemini meeting notes, local Zoom transcripts, Jira updates, and accepted Cards. Uses the same evidence-triage pipeline as daily-observations at a weekly scope."
metadata:
  author: "observations"
  version: "4.1.0"
---

# Weekly Observations

Own the weekly Observations outcome over the rolling 7-day `America/Chicago` window (`now - 7 days` through `now`): ingest unprocessed Gemini meeting notes, local Zoom transcripts (when accessible), and enabled read-only Jira updates; log workstream-matched meeting transcripts as activities in their Living Pulse Docs (even when a meeting yields zero proposals); auto-append novel traceable factual Cards; present numbered interpretive proposals for approval; and render the weekly executive briefing Doc and Index row—all within the v4 `<= 10,000` tokens/month budget (`0` tokens on quiet weeks).

## Load before acting

Read these Markdown contracts before reading sources or writing artifacts (when local shell is available, validate receipts and signals via `.agents/scripts/obs_validate.py` instead of loading `.agents/contracts/agent-runtime/run-receipt.schema.json` and `.agents/contracts/agent-runtime/agent-signal.schema.json` into prompt context):

1. `.agents/contracts/agent-runtime/package-contract.md`
2. `.agents/contracts/agent-runtime/artifact-registry.md`
3. `.agents/contracts/observations/sheet-contract.md`
4. `.agents/contracts/observations/pulse-routing-contract.md`
5. `.agents/contracts/observations/weekly-synthesis-contract.md`
6. `.agents/contracts/observations/weekly-review-template.md`

When a contract conflicts with this package, stop and report the exact conflict. Do not invent a compromise.

## Trigger and run profile

- Normal trigger: scheduled **Weekly Observations** run (Wednesdays at 5:00 PM `America/Chicago`, via scheduled task or `obs_run.py weekly`). Manual runs are allowed for testing, recovery, or custom windows.
- **Same workflow as `daily-observations`, weekly timespan:** `weekly-observations` uses a rolling 7-day window (`now - 7 days` → `now` CT via `obs_preflight.py window --cadence custom`), whereas `daily-observations` uses a single calendar day (`--cadence daily`). Both execute the same deterministic v4 pipeline (`obs_run.py`, `obs_preflight.py`, `obs_zoom.py`, `obs_extract.py`, `obs_pulse.py`, `obs_ledger.py`).
- **Token-discipline CLI rule:** Treat `.agents/scripts/obs_*.py` as black-box CLIs (**never call `read_file` on `obs_*.py` or `tests/test_obs_*.py`**), skip loading external `gdrive`/`gdocs`/`gsheets`/`jira` `SKILL.md` manuals (~30K tokens) when `obs_run.py` / `obs_sources.py` succeeds, pass `--compact-stdout` (`obs_run.py weekly --fetch-live --sync-pulse --write-auto-cards --compact-stdout`) and `--out <file> --summary-only` (including on `obs_preflight.py check-deltas`) so raw transcripts and Sheet dumps never flood stdout, and always write Sheet rows to explicit `Cards!A{start}:U{end}` / `Connections!A{start}:F{end}` ranges (never `gsheets mutate append`).
- Logical idempotency key: `weekly-observations + window end date`.

## Scheduled automation setup (Antigravity)

When a new user wants to automate Weekly Observations in Antigravity:

1. **Sign in first:** Connect Google Drive, Docs, and Sheets in the Plugins Manager (`gdrive`, `gdocs`, `gsheets`) and authenticate `acli` if Jira reads are enabled. *(Credentials remain in each plugin/CLI; `sidecar.json` only stores permission grants.)*
2. **Run manually once:** Execute `"Run weekly Observations"` interactively to bootstrap the canonical `Observations` Drive folder and `Observations Cards` Sheet and verify authentication.
3. **Create and enable the automation:** Run `/automation` (recommended schedule: `CRON_TZ=America/Chicago 0 17 * * 3` — Wednesdays at 5:00 PM CT), accept the live test run, and ensure `agent_permissions` in `sidecar.json` includes the full grant set below (so quiet test weeks do not omit mutation grants), then toggle **Weekly Observations** on in the Automations dashboard:

```json
"agent_permissions": {
  "workspace_uris": [
    "file://<ABSOLUTE_PATH_TO_OBSERVATIONS_REPO>"
  ],
  "access_grants": [
    "command(python3)",
    "command(gdrive readonly)",
    "command(gdrive mutate)",
    "command(gdocs readonly)",
    "command(gdocs mutate)",
    "command(gsheets readonly)",
    "command(gsheets mutate)",
    "command(acli jira)"
  ]
}
```

*(Omit `command(acli jira)` if Jira is not used; add local Zoom folder read access only if local Zoom transcript scanning is desired. If `obs_run.py` falls back to 0-token mode because no direct REST API key is configured for `obs_llm.py`, perform bounded synthesis and numbered proposal drafting inline over `obs_extract.py`'s ranked snippets—never write interpretive Cards without user approval.)*

## Authority

### Permitted reads

- unprocessed Gemini meeting-note Docs matching `drive_notes_suffix` (default `*Notes by Gemini`), enabled local Zoom `.txt` transcripts under `zoom_local_root` (when accessible), and enabled read-only Jira updates for project keys configured in `Settings!B9` / `Settings!E:G` within the rolling 7-day window;
- accepted Cards and valid directed Connections in the canonical `Observations Cards` Sheet (bounded via `obs_ledger.py match-and-dedupe` / `weekly-packet`);
- the user's Pulse routing config (`--pulse-config`, `pulse_config_path` in `Settings`, or `~/.observations/pulse-routing.json`, defaulting to the empty template `.agents/contracts/observations/pulse-routing.json`) and target Living Pulse Docs;
- the `Weekly Synthesis Index` and `Observations Weekly` NotebookLM notebook when generating the weekly executive briefing.

### Permitted writes

- log workstream-matched meeting transcripts/notes as dated activity sections in their matching Living Pulse Doc (`obs_pulse.py route` + `merge-doc`), even when the meeting yields zero proposals;
- append novel, traceable factual `activity`, `artifact`, and speaker-attributed `quote` Cards to `Observations Cards`;
- write approval-gated interpretive Cards (`assumption`, `learning`, `insight`, `decision`, `task`) and Connections **only** after explicit user selection (`obs_ledger.py prepare-writes --approved-by-user`);
- advance `Settings` scan watermarks (`last_zoom_successful_scan_at`, `last_drive_notes_scan_at`, `last_jira_scan_at`) **only** on `complete` runs;
- create or update the canonical weekly executive briefing Google Doc and `Weekly Synthesis Index` row.

### Prohibited actions

- Never write interpretive Cards or Connections without explicit user approval.
- Never write raw transcripts or raw source-inventory rows into `Observations Cards`.
- Never mutate Jira, delete Drive sources, or duplicate an already-logged session in a Living Pulse Doc.
- Never create a second Doc, Index row, or track deck for the same reporting window.

## Reasoning

Always apply `synthesize-evidence` and `explain-it` over the bounded `weekly-packet`. When no `validate-it` trigger applies, execute `synthesize-evidence` + `explain-it` in a **single-pass** structured synthesis and leadership framing to avoid re-feeding the weekly packet across multiple turns. Invoke `validate-it` (and pull targeted raw transcript slices) only when a material contradiction, causal claim, completion claim, or attribution conflict could change the bottom line.

Shared reasoning skills receive bounded inputs and return analysis only. They do not select sources, write artifacts, publish output, or broaden this package's authority.

## Run sequence

1. Compute and state the run profile, exact `America/Chicago` window, Wednesday key, and whether Wednesday is partial (`python3 .agents/scripts/obs_preflight.py window`).
2. Locate the canonical Sheet, weekly folder, Index, and NotebookLM notebook. Stop on ambiguous canonical resources.
3. Build the accepted in-window packet and resolved valid Connections via `python3 .agents/scripts/obs_ledger.py weekly-packet` without loading out-of-window rows into LLM context or counting a Connection as independent evidence.
4. Select high-signal linked raw notes before considering the prior weekly briefing (attaching Drive links in NotebookLM when available, while keeping full raw Transcript tabs out of agent prompt context unless `validate-it` needs targeted verification). Record capacity omissions and reasons.
5. Run `synthesize-evidence` + `explain-it` in a single pass (branching through `validate-it` first only when a material tension or causal/attribution conflict applies).
6. Create or update the canonical Doc using the exact section order in the weekly contract.
7. Create useful track-specific Studio decks only when NotebookLM is available and accepted evidence supports the track. Never fabricate a link.
8. Create or update the single Wednesday-keyed Index row and verify read-back (`obs_ledger.py verify-readback`).
9. Ask the user before detaching temporary NotebookLM sources. If the user has not confirmed, retain them and report cleanup pending.
10. Validate with `obs_validate.py` (when shell is available) and emit the run receipt and only source-linked advisory signals.

## Completion and failure behavior

- `complete`: the canonical Doc and Index row are verified, and every applicable deck is linked or truthfully marked not created.
- `partial`: the Doc is useful and verified, but NotebookLM, a source, a deck, cleanup, or the Index is pending or unavailable.
- `awaiting_approval`: current-run confirmation is needed before detaching temporary NotebookLM sources or approving numbered proposals.
- `blocked`: no safe weekly result can be produced because the canonical source or target is ambiguous or inaccessible.

A quiet week still creates or updates the Doc and Index with zero accepted evidence, near-misses, open questions, and what to watch. Missing NotebookLM capability never blocks the canonical Doc.

## Signals

Signals are optional, advisory, expiring pointers—not evidence. Allowed types are:

- `weekly-synthesis-ready` for a verified canonical briefing;
- `material-contradiction` when cited evidence materially conflicts; and
- `source-gap` when a missing or stale source changes confidence.

Every signal must satisfy `.agents/contracts/agent-runtime/agent-signal.schema.json`, cite governed sources, and require receiver re-verification.

## Final response

Return the run receipt fields required by the runtime schema plus:

- run profile, exact window, and Wednesday key;
- canonical Doc and Index links;
- applicable deck links or truthful pending/not-created reasons;
- accepted evidence count and selected raw-source count;
- bottom line, material contradiction, and key limitation;
- cleanup state; and
- emitted signals, or `none`.
