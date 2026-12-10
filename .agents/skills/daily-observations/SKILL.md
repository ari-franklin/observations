---
name: daily-observations
description: "Run the scheduled or manual daily Observations evidence review from Gemini meeting notes, local Zoom transcripts, and enabled read-only Jira sources. Use for today's Observations triage, evidence capture, quotes, daily proposals, or the daily 5:00 p.m. run. Do not use for weekly synthesis or reinforcement review."
compatibility: "Requires connected Google Drive and Google Sheets access plus read access to the configured local Zoom transcript root. Enabled Jira reads require authenticated Atlassian CLI access. Google Chat remains disabled until its configured reader is enabled."
metadata:
  author: "observations"
  version: "1.1.0"
---

# Daily Observations

Own the daily evidence-triage outcome for the current calendar day in `America/Chicago`. Preserve facts separately from interpretation, maintain source traceability, never turn a paraphrase into a quote, and keep user-visible outputs identical while minimizing token spend.

## Trigger and boundary

- Same evidence-capture, Pulse-logging, and proposal pipeline as `weekly-observations`, scoped to a **single calendar day** (`America/Chicago`) for on-demand/manual runs (`obs_run.py manual --date YYYY-MM-DD`) or an optional daily 5:00 p.m. schedule.
- Advancing watermarks after a daily/manual run ensures the next scheduled `weekly-observations` run does not re-process or re-spend tokens on already-captured meetings.
- Do not run reinforcement review.
- Do not read Gmail, audio/video recordings, or disabled Google Chat.
- Read local Zoom text transcripts only through the bounded read-only source contract.
- Jira is read-only and limited by the configured daily source contract.
- Route workstream-matched meeting transcripts to their Living Pulse Doc via `../../scripts/obs_pulse.py` under `../../contracts/observations/pulse-routing-contract.md`, even when a meeting produces zero proposals.

## On-demand single Notes document

When asked to review one specific Gemini Notes document, obtain its Google Docs document ID and meeting date, then run `python3 .agents/scripts/obs_run.py manual --date YYYY-MM-DD --document-id DOCUMENT_ID --fetch-live --sync-pulse --write-auto-cards --no-llm --compact-stdout`. Use the compact packet and the existing synthesis and approval process below. This targeted run skips Jira and local Zoom and must not advance shared source watermarks, including after approval. Do not interpret a missing or inaccessible document as a quiet run. The document must be discoverable within the specified date window; ask for its date if unknown. A scheduled run can later encounter it again, so keep normal deduplication enabled. Sieve sync remains a separate action.

## Token-discipline rules (black-box CLI & warm cache)

- **Black-box scripts & tests:** Treat all `.agents/scripts/obs_*.py` tools as black-box CLIs. **Never call `read_file` on `obs_*.py` or `tests/test_obs_*.py`** during a triage run (`--help` only if a flag is genuinely unknown), and never load raw multi-tab transcript files or full `Cards` JSON dumps into prompt context.
- **Skip external plugin manuals on the fast path:** When `obs_run.py` / `obs_sources.py` handles Google Drive, Docs, Sheets, and Jira (`--fetch-live`, `--sync-pulse`, `--write-auto-cards`, `write-ledger`), **do not load** external `gdrive`, `gdocs`, `gsheets`, or `jira` `SKILL.md` manuals (~30K tokens) unless `obs_run.py` fails and a direct raw CLI fallback is required.
- **Quiet stdout everywhere:** Always pass `--compact-stdout` to `obs_run.py` and `--out <file> --summary-only` to `obs_preflight.py check-deltas`, `obs_extract.py`, `obs_pulse.py`, and `obs_ledger.py` so multi-kilobyte transcripts and rows stay on disk rather than entering conversation history. Avoid inline `python3 -c` quote-escaped scripts and interactive TTY pagers (`acli jira workitem view`).
- **Explicit Sheet ranges & post-pause approval writes:** Always write `Cards` and `Connections` to explicit `Cards!A{start}:U{end}` / `Connections!A{start}:F{end}` ranges + `obs_ledger.py verify-readback` (never `gsheets mutate append`). If Phase 2 approval runs after an idle human pause where subprocess `obs_sources.py write-ledger` lacks an injected CLI token (`auth: cannot fetch token`), invoke top-level `gsheets mutate batch <SPREADSHEET_ID> -f <ops.json>` directly on the prepared explicit ranges and verify read-back in one turn.
- **Strict Connection endpoint matrix (avoid trial-and-error):** `supports` / `challenges`: factual evidence (`activity`, `artifact`, `quote`, `outcome evidence`) -> `assumption` | `learning` | `insight`; `informs`: `insight` (exact v2 type `insight`, not legacy `explanatory insight`) -> `decision`; `promoted to`: lower claim -> higher claim; `validates` / `refines` / `contradicts` / `outcome of`: `outcome evidence` -> claim | `decision`.

## Progressive contract loading

Do not load all source contracts before checking whether delta sources exist:

1. Run preflight first (`../../scripts/obs_preflight.py` and `../../scripts/obs_zoom.py` when local shell is available) and read `Settings!A1:K20` from the canonical `Observations Cards` Sheet. If the user asks to `"Set up Observations"`, or if no canonical Sheet exists yet or `Settings!B3` (`spreadsheet_id`) is blank, load `../../contracts/observations/onboarding-walkthrough.md` and complete guided first-time onboarding before running a daily review.
2. Read enabled sources dynamically from `Settings!A1:K20` (`drive_notes_suffix`, `jira_project_keys`, `zoom_local_root`, `user_name`, and `I:K` team/bet mappings). Skip Jira when `jira_project_keys` is blank or no Jira source rows are `TRUE`, and skip local Zoom when `zoom_local_root` is blank or disabled. If zero eligible new Gemini Docs, enabled local Zoom transcripts, or enabled configured Jira updates exist in the window, return the concise quiet daily changelog and a receipt built by `obs_preflight.py quiet-receipt --settings-json <settings.json>` (validated via `../../scripts/obs_validate.py receipt`) without loading synthesis contracts or `Cards` history.
3. When deltas exist, load base contracts:
   - `../../contracts/agent-runtime/package-contract.md`
   - `../../contracts/observations/sheet-contract.md` (load `../../contracts/observations/sheet-migration-v1-to-v2.md` **only** if `Settings!B2 == "1"`)
   - `../../contracts/observations/daily-review-template.md`
4. Load source contracts **only** for sources enabled and active in this run:
   - `../../contracts/observations/jira-source-contract.md` when enabled Jira rows are queried or report a preflight failure;
   - `../../contracts/observations/zoom-transcript-source-contract.md` when Zoom is enabled and has eligible/deferred/failed items;
   - `../../contracts/observations/chat-receiver-contract.md` only when `Settings` enables a supported Chat reader.
5. Load and use `synthesize-evidence` in `daily` mode over the bounded candidate packet and Top-K related accepted Cards.

## Canonical setup

Locate and reuse the single canonical Observations folder and Observations Cards Sheet under the Sheet contract. Create them only when neither exists. Stop before writing when duplicates make the canonical item ambiguous.

## Workflow

When local shell + Google CLIs (`gdrive`, `gdocs`, `gsheets`) are available, prefer the one-shot fast path in step 1 before falling back to granular steps:

1. **Fast-path CLI execution (preferred — keeps context `< 60K` tokens across Phase 1 & Phase 2):** Run `python3 .agents/scripts/obs_run.py manual --date today --fetch-live --sync-pulse --write-auto-cards --no-llm --compact-stdout` (or `--hours 72` / `--start` / `--end` for rolling M/W/F windows; uses `obs_preflight.py`, `obs_zoom.py`, `obs_pulse.py`, `obs_extract.py`, `obs_ledger.py`, and `obs_sources.py write-ledger` under the hood in a single turn). If `"quiet": true`, return the quiet changelog and validated receipt immediately. Otherwise read **only** the compact `<run_id>.packet.json` (`<= 1,500` tokens of ranked snippets + novel factual IDs + Top-8 related Cards), skip straight to step 6 (`synthesize-evidence`) to draft numbered proposals without re-reading raw Docs, and after user selection run `obs_ledger.py prepare-writes --approved-by-user --out <file> --summary-only` + `obs_sources.py write-ledger --prepared-json <file>` (or top-level `gsheets mutate batch` + `verify-readback` if resuming after an idle token timeout).
2. *(Connector-only / granular fallback)* Compute the `America/Chicago` window (`python3 .agents/scripts/obs_preflight.py window --cadence daily`, or `--cadence custom --hours 72`), read `Settings!A1:K20`, scan local Zoom metadata/files via `python3 .agents/scripts/obs_zoom.py scan` when accessible, check Drive `Notes by Gemini` metadata and bounded Jira metadata (`key,status,summary`), and evaluate `obs_preflight.py check-deltas --out <file> --summary-only` (`--is-custom-window` on manual/rolling windows). Short-circuit cleanly on quiet windows.
3. Pair same-meeting Zoom and Gemini records via `obs_zoom.py correlate` so correlated records count once.
4. Inspect Gemini `Summary` and `Notes` tabs first to locate decision, blocker, tension, or metric moments, then read targeted `Transcript` speaker slices (or `obs_zoom.py slice`) to verify exact quotes and speaker headers—reading a full raw transcript only when the Doc is short (`< 1,500` words) or lacks structured Notes.
5. Check duplicates and retrieve at most `top_k <= 8` related accepted `Cards` via `python3 .agents/scripts/obs_ledger.py match-and-dedupe --out <file> --summary-only` (or compact `Cards!A:G` + `Cards!Q:R` ranges in connector-only mode before reading `H:P` only for matched rows).
6. Use `synthesize-evidence` (`daily`) to classify, rank, preserve contradictions, and separate facts from interpretations.
7. Validate and assign IDs for automatic novel `activity`, `artifact`, and `quote` Cards via `obs_ledger.py prepare-writes --out <file> --summary-only`, write them via `obs_sources.py write-ledger --prepared-json <file>`, and verify read-backs via `obs_ledger.py verify-readback`.
8. Present assumptions, learnings, insights, decisions, outcome interpretations, tasks, and interpretive Connections as numbered proposals.
9. Write only proposals the user explicitly selects (`obs_ledger.py prepare-writes --approved-by-user --out <file> --summary-only` + `obs_sources.py write-ledger --prepared-json <file>`) and verify every Sheet write via `verify-readback`, reporting accepted Card and Connection IDs. Unselected proposals are rejected and not stored.
10. Advance `Settings` scan watermarks (`last_zoom_successful_scan_at`, `last_drive_notes_scan_at`, `last_jira_scan_at`) via `obs_preflight.py plan-watermarks --state complete` **only** after complete source processing and proposal disposition.
11. Validate any outgoing signals and the final receipt with `obs_validate.py` (when shell is available) and return the daily changelog and run receipt.

## Evidence and quote rules

- Attribute a quote to a person only when the transcript explicitly labels the speaker.
- Use the verbatim excerpt as both Title and Exact evidence for a quote Card.
- Attribute unlabeled Summary or Notes text to the source Doc, not a person.
- Attribute a Zoom quote only from an explicit bracketed speaker header (`attributed: true` in `obs_zoom.py`).
- Suppress duplicates within a meeting and against accepted Cards without creating suppression rows. Zoom and Gemini records of the same meeting are correlated, not independent corroboration.
- Render a Drive source as a clickable hyperlink when a URL is available.
- Render a local Zoom source as the contract's plain-text absolute path and SHA-256 reference; never claim a local path is a remote link.

## Approval boundary

- Automatic: novel activity, artifact, or exact excerpt with a traceable source.
- Approval-gated: assumption, learning, insight, decision, outcome interpretation, task, and every interpretive Connection.
- Never mutate Jira.

## Completion and reruns

Use `daily-observations + requested calendar window` as the idempotency key. A same-window rerun rechecks accepted Cards and adds only newly discovered, non-duplicate evidence. It never duplicates earlier writes. Source scan watermarks remain unchanged while proposals are pending (`awaiting_approval`) or source enumeration is incomplete (`partial` / `blocked`).

End as `complete`, `partial`, `awaiting_approval`, or `blocked` under the shared package contract. Pending proposals produce `awaiting_approval`; an unavailable optional source with useful remaining evidence produces `partial`.

## Signals and receipt

Permitted signals are `evidence-ready`, `decision-captured`, and `source-gap`. Every signal conforms to `../../contracts/agent-runtime/agent-signal.schema.json`, cites governed sources, and remains advisory.

End with the changelog required by the daily template and a receipt conforming to `../../contracts/agent-runtime/run-receipt.schema.json` (validated via `obs_validate.py receipt` rather than loading the JSON schema files into prompt context).

## Recommended low-token M/W/F automation prompt

To keep total fresh input around `~80K–150K` tokens (including the post-pause cold-cache reload when replying with approved proposal numbers), invoke `obs_run.py` as a single one-shot command rather than listing each sub-script step-by-step:

```text
Run Observations triage in `<PATH_TO_OBSERVATIONS_REPO>` for the rolling 72-hour window ending now in `America/Chicago` using `.agents/skills/daily-observations/SKILL.md`.
Use the one-shot fast path (`python3 .agents/scripts/obs_run.py manual --hours 72 --fetch-live --sync-pulse --write-auto-cards --no-llm --compact-stdout`) and do not read `obs_*.py`, `tests/`, or external `gdrive`/`gdocs`/`gsheets`/`jira` SKILL.md manuals unless `obs_run.py` fails. Synthesize inline over `<run_id>.packet.json` only, present numbered interpretive proposals for explicit approval, hold Settings watermarks while partial or awaiting approval, and validate the run receipt via `obs_validate.py`.
```
