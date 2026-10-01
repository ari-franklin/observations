# Gemini Meeting Importer

> Generated 2026-10-01 via reasons-lite skill.
> REASONS canvas (Fowler, *Structured Prompt-Driven Development*).
> Source: prompts/2026-10-01-gemini-meeting-importer.md

## Requirements

Implement the approved Gemini Meeting Importer feature for Observations-Lite.

- Replace the manual meeting-indexing step with an optional, user-owned Apps Script importer for each copied Observations Sheet.
- The importer must run every 10 minutes, with a 24-hour initial lookback, and discover Google Docs visible to the installing user whose names end in `Notes by Gemini`. For names using the established `YYYY/MM/DD HH:MM TZ` or `YYYY_MM_DD HH_MM TZ` convention, it must derive the meeting title and `Source date` from that filename; use document creation time only when that date is absent or malformed.
- It must add one neutral `Activity` row per new source document to the existing `Cards` tab. Store source metadata and the Google Doc link only; do not store the note body, summaries, evidence, or interpretations.
- Preserve the existing Observations-Lite behavior: `@run-lite-review` and `@run-weekly-pulse` still open source links, capture direct evidence in `Cards`, and place all interpretation in `Review` for explicit approval.
- Add a `gemini_import_enabled` Settings control. Import must stop safely when it is disabled or when `source_mode` is not `gemini_notes`; existing imported Cards must remain unchanged.
- Retire `@index-meeting-notes` from the standard Project Kit and user-facing installation flow. The kit and landing page should describe automatic Gemini indexing and the remaining five skills.
- Update documentation, package contents, and tests so the feature is installable and verifiable from a clean copied Sheet.
- Definition of done: all approved acceptance criteria in `.project-notes/stories/2026-09-30-NA-gemini-meeting-importer/design.md` are met; repository checks pass; and the documented manual test verifies import, deduplication, pause behavior, recovery, and the existing Cards/Review boundary.

## Entities

- **Gemini note document** — an accessible Google Doc whose name ends in `Notes by Gemini`; its Drive file ID is the stable source identity.
- **Imported meeting activity** — one neutral `Cards` row representing that source document. Its durable identity is `Card ID = gemini:<Drive-file-id>`.
- **Importer settings** — the existing `source_mode`, `source_scope`, and `team_context`, plus new `gemini_import_enabled`; read before every import run.
- **Import state** — script-owned cursor, processed-source markers, pending retry information, error count, and trigger state held outside the Sheet’s user-facing data.
- **Review source set** — imported Activity rows within the configured review window; Lite Review and Weekly Pulse use their source links to read the original documents.
- **Review proposal** — an existing `Review` row created only by the review skills when source-grounded interpretation requires user approval.

Invariants:

- One Drive file ID maps to at most one imported Activity Card.
- An imported Activity is source metadata, not accepted interpretation.
- The original Google Doc remains the source of truth for meeting content.

## Approach

Create a portable Apps Script package within the Project Kit and keep the static React installer as the installation guide—not as a runtime integration.

The importer adapts the supplied working script’s Drive discovery, filename parsing, trigger, lock, cursor, retry, diagnostic, and failure-email mechanisms. Replace its Notion-specific configuration, upload, page creation, and native meeting-notes block behavior with Sheet configuration and `Cards` activity-row writes.

Use this flow:

1. One-time setup validates the copied Sheet and required `Cards`/`Settings` headers, writes or confirms `gemini_import_enabled`, records the target Sheet ID in script properties, and installs a single 10-minute trigger.
2. Each trigger run acquires a lock, reads Settings, exits without writing when import is disabled or the source mode changed, then scans accessible matching Docs.
3. For each candidate, check its durable `gemini:<Drive-file-id>` Card ID before writing. Append a header-mapped Activity row only for a novel source; update cursor/state only after successful processing.
4. Preserve the existing five retry limit and notification behavior. Provide diagnostic and uninstall/pause instructions.
5. Change the review skills so Gemini source selection is driven by imported Activity rows and their original source links, not by the retired manual indexing skill.

We are **not** building Zoom or Jira adapters, storing full meeting-note text, changing the `Cards`/`Review` approval model, adding a server/backend, or building the future standalone Observations Inbox in this feature.

## Structure

- `apps-script/gemini-meeting-importer/Code.gs` — portable Apps Script implementation: configuration, Sheet-header resolution, Drive discovery, deduplication, trigger lifecycle, diagnostics, retry state, and failure notification.
- `apps-script/gemini-meeting-importer/README.md` — user-facing copy/paste/install, authorization, pause, uninstall, and troubleshooting instructions for a copied Observations Sheet.
- `scripts/build-project-kit.mjs` — package the `apps-script/` importer materials into `observations-lite-project-kit.zip`.
- `skills/index-meeting-notes/` — remove from the standard package.
- `skills/README.md`, `project/PROJECT-SETUP.md`, `README.md`, `docs/technical-reference.md`, and relevant legacy prompt artifacts — remove manual-index guidance and document importer ownership/boundaries.
- `src/content.ts`, `src/App.tsx`, `src/App.test.tsx` — replace the manual-index landing-page content with automatic Gemini indexing and a five-skill guide.
- `src/project-kit.test.ts` and `src/skill-package.test.ts` — assert the packaged importer is present and the retired skill is absent; retain the evidence-boundary assertions.
- `template/README.md` — document the required `gemini_import_enabled` Settings row and Cards import contract.

The published Google Sheet template is external to this Git repository. Do not modify its live copy or sharing settings during implementation without explicit user confirmation; make the repository artifacts accurately document the required template change.

## Operations

1. Inspect the approved design and existing package flow before editing: `.project-notes/stories/2026-09-30-NA-gemini-meeting-importer/design.md`, `scripts/build-project-kit.mjs`, the five retained skills, and the existing package/UI tests.  
   Verify: identify every current `index-meeting-notes` reference before removing or changing it.

2. Add `apps-script/gemini-meeting-importer/Code.gs` by adapting only the reusable parts of the supplied Gemini-to-Notion script: matching-Doc discovery, meeting title/date parsing, normalized meeting keys, script lock, persisted cursor/state, retries, diagnostics, failure email, and trigger installation.  
   Verify: the new script has no Notion URL, token, upload, page, or block logic.

3. Implement Sheet-target configuration and setup in the Apps Script. Resolve the target `Cards` and `Settings` columns by header name; validate the required headers; persist the copied Sheet ID; add/confirm the `gemini_import_enabled` setting; install exactly one 10-minute trigger; and provide pause/uninstall/health-check utilities.  
   Verify: setup fails clearly rather than writing to a sheet with missing required headers.

4. Implement import behavior. On every run, acquire the script lock; reread Settings; exit safely when disabled or not in `gemini_notes` mode; discover matching Docs; and append only header-mapped Activity rows for novel Drive IDs.  
   Verify: each output row has the approved `Cards` mapping, no source-body text, and `Card ID = gemini:<Drive-file-id>`.

5. Add durable deduplication and recovery behavior. Check both script state and existing `Cards` Card IDs before appending; advance cursors only after successful writes; preserve pending work for later retries; and notify the installer after the fifth failure.  
   Verify: reruns, reset state, and overlapping executions cannot add a second row for the same source.

6. Add `apps-script/gemini-meeting-importer/README.md` and package it through `scripts/build-project-kit.mjs`.  
   Verify: `npm run package-skills` produces a kit containing the importer source and its setup guide.

7. Retire manual index distribution. Remove `skills/index-meeting-notes/` from the standard kit and update skill/package tests, project setup, skill guide, README, technical reference, and prompts accordingly.  
   Verify: the generated kit contains five skill ZIPs and no `index-meeting-notes` ZIP or directory.

8. Update the static landing page to describe automatic Gemini indexing, the one-time importer installation, and the remaining five skills. Preserve the existing explanations of evidence capture and review-gated interpretation.  
   Verify: React tests assert the new install path and no longer expect the retired skill.

9. Update retained review-skill instructions so their Gemini source selection begins from imported, in-window Activity Cards and follows each source link to the original Doc.  
   Verify: wording still requires `Settings`, `Cards`, and `Review` to be read first; direct evidence remains in `Cards`; interpretations remain in `Review`.

10. Run `npm run test`, `npm run typecheck`, `npm run lint`, and `npm run build`. Perform the approved manual test on a copied Sheet with two matching test Docs, including repeat-run, pause, recovery, and Lite Review boundary checks.  
    Verify: report command results and each manual-test outcome; do not claim that the live template was changed unless it was explicitly authorized and verified.

## Norms

- Runtime and UI: TypeScript React application built with Vite; use the existing functional component and exported-content patterns in `src/App.tsx` and `src/content.ts`.
- Node version: honor `package.json`’s `node >=22` requirement.
- Tests: use Vitest with the configured `jsdom` environment and React Testing Library patterns already present in `src/App.test.tsx`; use the existing `adm-zip` package for Project Kit assertions.
- Validation commands: `npm run test`, `npm run typecheck`, `npm run lint`, and `npm run build`.
- Linting: follow `eslint.config.js` and keep `eslint . --max-warnings 0` clean.
- Packaging: retain the deterministic build flow in `scripts/build-project-kit.mjs`; the downloadable ZIP is generated before tests/build.
- Commit style: use the repository’s conventional imperative prefixes, such as `feat:`, `fix:`, and `docs:`.
- Apps Script: use plain portable Apps Script JavaScript with existing Google service conventions (`DriveApp`, `SpreadsheetApp`, `PropertiesService`, `LockService`, `ScriptApp`, and `MailApp`; use `UrlFetchApp` only where needed). The shipped importer manifest must request the least-privilege Google scopes needed for Drive read, Sheets read/write, trigger management, failure-email delivery, and installer identity. Keep external credentials out of the importer because Phase 1 is Google-only.
- Documentation: use plain language for nontechnical setup steps and state what did or did not persist when access or write capability is missing.

## Safeguards

- Must never write a Gemini note’s full body, generated summary, quote, decision, interpretation, or relationship during import.
- Must always preserve the original Google Doc link and use the Drive file ID as the durable import identity.
- Must never create more than one `Cards` Activity row for the same `gemini:<Drive-file-id>`, including after a property reset, reinstall, retry, or overlapping trigger run.
- Must always read `Settings` before scanning Drive or writing `Cards`; do nothing when `gemini_import_enabled` is false or `source_mode` is not `gemini_notes`.
- Must never treat imported Activities as evidence of an accepted insight. Only retained review skills may write direct evidence to `Cards`; only explicit user approval may move interpretation from `Review`.
- Must never remove or alter existing `Cards`, `Review` rows, formulas, validation, formatting, or template sharing as part of import.
- Must not add Zoom, Jira, a backend, API keys, OAuth secrets, full-text Inbox storage, or unrelated cleanup in this feature.
- Must not modify the live Google Sheet template, install a trigger, authorize an account, send a failure email, or make any other external change without the user’s explicit action/approval at that time.
- Must stop at the first unresolved discrepancy between the approved design and repository/template reality; explain it and ask before widening scope.
- If implementation reality diverges from this prompt, update this prompt artifact first, then change the code.

---

## How to use this prompt

1. Paste this whole document into your Windsurf / Codex / Cursor prompt window.
   OpenCode is equally valid; this prompt should stay portable across all of them.
2. Append: *"Implement Operations 1-N. Honor Norms and Safeguards. Stop at the first ambiguity and ask."*
3. **When reality diverges from this prompt, fix the prompt first**, then regenerate. This file is the source of truth, not the code.
