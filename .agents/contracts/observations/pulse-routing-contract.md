# Workstream Pulse Doc Routing Contract

Load this contract when routing reviewed meeting notes or local Zoom transcripts to user-configured Living Google Docs (`PULSE`).

## Trust-tier model (3 tiers)

Observations and Sieve organize Context Library sources into three trust tiers (replacing the older 4-tier `VERIFIED`/`EVERGREEN`/`PULSE`/`INBOX` split):

1. **`VERIFIED` — High trust / current truth:** Human-approved Observations proposals (decisions, learnings, insights) plus canonical evergreen reference docs (Lore, standards, syllabi). *"Believe this first."*
2. **`PULSE` — Medium trust / moving stream:** Living chronological logs updated by Observations/Sieve (meeting transcripts, session notes, Miro/Jira snapshots, auto-captured activities). *"Recent context, may contain noise or superseded ideas."*
3. **`INBOX` — Low trust / temporary:** One-off uploads and unvetted context waiting to be promoted or dropped. *"Treat as provisional."*

## Purpose

Even when a meeting produces **zero** interpretive proposals (and zero novel `Observations Cards`), a meeting that belongs to an active workstream should be logged as a dated session activity (with its notes/transcript) in that workstream's Living `PULSE` Doc so Gemini Notebook stays at one source slot per workstream without polluting `VERIFIED` truth.

## Routing rules

1. Match each reviewed meeting (Gemini `Notes by Gemini` Doc or local Zoom transcript) against the user's private Pulse config (`--pulse-config <path>`, `pulse_config_path` in `Settings`, or `~/.observations/pulse-routing.json`, falling back to the empty template `.agents/contracts/observations/pulse-routing.json`) using case-insensitive pattern matching on the meeting title.
2. Matching runs identically in both **weekly** (`obs_run.py weekly`, rolling 7 days) and **daily/manual** (`obs_run.py manual`, 1 calendar day) modes, at **0 LLM tokens**.
3. If a meeting matches a configured workstream:
   - Stage a `pulse_entry` targeting that workstream's configured Living Pulse Doc (`pulse_doc_id` / `pulse_folder_id`).
   - Format the entry as a dated session section (`## <Meeting Title> — YYYY-MM-DD (CT)`) containing the activity metadata, traceable source link or local Zoom path + SHA-256 reference, and the full notes/transcript utterances.
   - Never duplicate a session already present in the Pulse Doc (`merge-doc` checks the session heading, source URL, and SHA-256 idempotently).
   - Update the Pulse Doc header's `Last Synced (UTC)` and `Sessions Included` lines in place.
4. If a meeting does **not** match any configured workstream:
   - Leave the raw transcript in its original source location (Google Drive or local Zoom).
   - Do not create a raw-transcript row in `Observations Cards` and do not append to an unrelated Pulse Doc.
5. If a matched workstream has an empty `pulse_doc_id` (not yet created in Drive):
   - Locate an exact-name Google Doc (`pulse_doc_title`) inside `pulse_folder_id` before creating a new Living Pulse Doc.

## Explicit local text intake

A local TXT marked as a meeting uses its supplied title and source date for the usual workstream match and session key. Documents are eligible for Cards but do not route to Pulse. Preserve attributed and unattributed segments in source order and record the original path and SHA-256 digest. An already present session or digest is skipped, including a revision of an already present session. Report the skip rather than claiming to have updated the existing session. A failed export must stop the update to that document.
