# Gemini Meeting Importer: Design Document

**Date:** 2026-09-30  
**Type:** Feature  
**Jira:** None  
**Status:** Approved

## Problem Statement

Observations-Lite currently requires a user to run `@index-meeting-notes` to create a meeting inventory before the existing review skills can use Gemini/Meet notes. That manual step is unnecessary when Gemini meeting-note Google Docs are already available in Drive.

The product needs to maintain a traceable index of eligible Gemini meeting notes automatically, without changing the existing evidence and approval boundary: source evidence belongs in `Cards`, while interpretations remain proposals in `Review` until a user approves them.

## Context & Background

The current product is a static React installer and a Project Kit containing six ChatGPT skills. It has no backend or connector runtime. The copied Sheet is the durable workspace and has `Cards`, `Settings`, `Review`, and `Canvas` tabs.

The supplied working Apps Script already discovers Google Docs ending in `Notes by Gemini`, extracts meeting metadata from filenames, serializes trigger execution with a script lock, persists cursors and deduplication state in script properties, retries work, and sends an email after five failures. Its Notion-specific destination, file-upload, and meeting-notes-block code are not part of this feature.

## Proposed Approach

Ship a standalone, user-installed Apps Script in the Observations-Lite Project Kit. Each user copies the Observations template, configures the importer once for that copied Sheet, grants it Drive and Sheet access, and installs its existing 10-minute time-driven trigger.

On each run, the importer will:

1. Read `Settings` and stop unless `source_mode` is `gemini_notes` and `gemini_import_enabled` is enabled.
2. Discover accessible Google Docs that end in `Notes by Gemini`, using the existing filename, MIME-type, date, and normalized meeting-key logic.
3. For every newly discovered document, append one neutral `Activity` row in `Cards` with only source metadata and a source link.
4. Use a script lock, cursor, persisted state, and durable `Card ID` lookup to prevent duplicates and safely resume after failure.
5. Retain the current retry and fifth-failure email behavior.

`@run-lite-review` and `@run-weekly-pulse` remain responsible for opening the imported source links, adding direct evidence to `Cards`, and placing interpretations in `Review`. The importer never writes an interpretation or a source-document body into the Sheet.

### Data Flow

```mermaid
flowchart LR
  A[Gemini note Doc in Drive] --> B[Bound Apps Script]
  B --> C{Settings allows Gemini import?}
  C -->|No| D[Stop safely]
  C -->|Yes| E[Deduplicate by Drive ID]
  E --> F[Cards Activity row]
  F --> G[Lite Review / Weekly Pulse]
  G --> H[Evidence in Cards]
  G --> I[Interpretation in Review]
```

### Cards Import Contract

The importer resolves destination columns by exact header name rather than by fixed position. It writes one row per note with the following values:

| Cards field | Imported value |
| --- | --- |
| `Title` | Filename-derived meeting title |
| `Type` | `Activity` |
| `Team` | `team_context` from `Settings`, if present |
| `Source date` | Filename-derived meeting time; otherwise Doc creation time |
| `Source` | Original Google Doc URL |
| `Captured date` | Import time |
| `Source / speaker` | `Gemini Notes` |
| `What changed` | `Meeting indexed` |
| `Source tab` | `Gemini Notes` |
| `Discovered date` | Google Doc creation time |
| `Card ID` | `gemini:<Drive-file-id>` |
| `Status` | `accepted` |

All other fields stay blank. Deduplication uses both script state and the durable `Card ID`, so a script reset or reinstall cannot create a second row for the same Drive document.

`Settings` gains `gemini_import_enabled`. Setup enables it; setting it false pauses new imports without deleting imported Cards or triggers.

## Affected Files & Systems

| Area | Files / systems | Change |
| --- | --- | --- |
| Importer | New Apps Script source and setup guide in the Project Kit | Create |
| Kit builder | `scripts/build-project-kit.mjs` | Include importer materials |
| Skills | `skills/index-meeting-notes/` and `skills/README.md` | Retire manual index skill from standard kit |
| Project instructions | `project/PROJECT-SETUP.md` | Describe one-time importer setup and five remaining skills |
| Installer UI | `src/content.ts`, `src/App.tsx`, `src/App.test.tsx` | Replace manual-index copy with automatic Gemini indexing |
| Documentation | `README.md`, `docs/technical-reference.md`, legacy prompts as applicable | Document import boundary, install, pause, and recovery behavior |
| Tests | `src/project-kit.test.ts`, `src/skill-package.test.ts`, new importer/package coverage | Update and add coverage |
| User Sheet | Template `Settings` and `Cards` | Add `gemini_import_enabled`; importer appends Card activity rows |

## Alternatives Considered

### Alternative A: Bound Apps Script importer — selected

- **Approach:** A user-owned Apps Script indexes Gemini note Docs in their copied Sheet.
- **Pros:** Automates the manual index step, preserves the current review model, and keeps each user’s Drive authorization and data ownership local to their own Sheet.
- **Cons:** Requires one-time user authorization and only sees Drive files accessible to the installing account.

### Alternative B: Keep `@index-meeting-notes`

- **Approach:** Continue with manual ChatGPT-driven meeting indexing.
- **Pros:** No Apps Script installation or scheduled trigger.
- **Cons:** Retains the manual task the feature is meant to remove.

### Alternative C: Build the future Inbox immediately

- **Approach:** Store complete note bodies in a new Inbox tab and ship a separate lightweight product at the same time.
- **Pros:** Delivers a standalone meeting-notes view immediately.
- **Cons:** Expands scope, blurs the current `Cards` evidence model, and is deferred to a later phase.

## Critical Review

### Failure Modes

1. **Unintended import** — An unrelated Drive document matches the Gemini filename pattern.
2. **Incorrect title or date** — A filename does not follow the expected convention.
3. **Missing shared note** — The installing account does not have permission to read an otherwise relevant document.
4. **Duplicate or racing import** — Overlapping triggers or reset state attempt to create a second Card.
5. **Silent trigger failure** — A background execution fails without the user present.

### Unproven Assumptions

1. **Filename convention remains stable** — The importer assumes eligible Google Docs end in `Notes by Gemini`.
2. **Users can install triggers and grant the required permissions** — Workspace policy may block either action for some users.

### Strongest Counter-Argument

Background ingestion could write durable activity records outside ChatGPT’s per-run Settings discipline. The importer therefore reads `Settings` at the start of every run and does nothing when Gemini import is disabled or `source_mode` changes.

### Disposition

| Item | Response |
| --- | --- |
| Unintended import | Mitigated by exact suffix/MIME checks, source links, and an import enable switch |
| Incorrect title or date | Mitigated by parser reuse and document-creation fallback |
| Missing shared note | Accepted; setup and diagnostics state the access boundary |
| Duplicate or racing import | Mitigated by lock, state, cursor, and durable Card ID checks |
| Silent trigger failure | Mitigated by retry state and fifth-failure email |
| Filename convention | Accepted for Phase 1; revise source adapter when a provider changes its convention |
| Trigger authorization | Accepted; document workspace-policy limitation and recovery path |

## Acceptance Criteria

- [ ] The Project Kit includes a standalone Gemini importer and setup guide.
- [ ] A user can install it for their copied Sheet in one deliberate setup flow.
- [ ] Every newly visible matching Gemini note becomes exactly one neutral Activity row using the defined field mapping.
- [ ] Reruns, lock contention, and property resets do not duplicate a meeting.
- [ ] Disabling `gemini_import_enabled` or changing `source_mode` stops new imports without removing existing Cards.
- [ ] Existing Lite Review and Weekly Pulse behavior is unchanged: evidence is captured in `Cards`; interpretations remain proposal-only in `Review`.
- [ ] The landing page and kit no longer instruct users to run `@index-meeting-notes`; the standard kit contains five skills.
- [ ] Automated repository checks and the clean-Sheet manual test pass.

## Testing Strategy

### Automated Package and UI Tests

Verify that the generated Project Kit contains the importer materials, omits the retired index skill, and that installer text describes automatic Gemini indexing.

### Importer Functional Tests

Use a copied test Sheet and two matching Gemini note Docs. Verify one correctly mapped Activity row per document.

### Recovery Tests

Rerun the importer, reset its script properties, and create overlapping invocations. Verify no duplicate `Card ID` appears.

### Failure Tests

Make a test source inaccessible or the destination unavailable. Verify later retry behavior and the fifth-failure email path.

### Workflow Tests

Run Lite Review against an imported source link. Verify that direct evidence is written to `Cards` and interpretations only to `Review`.

### Manual Installation Test

Install from the generated Project Kit on a clean copied Sheet. Verify the one-time setup and the 10-minute scheduled behavior.

## Rollback Strategy

The feature is opt-in. A user can set `gemini_import_enabled` to false or remove the trigger; imported Cards remain intact and are never deleted automatically. A release rollback removes the importer from the kit and restores prior package guidance.

## Future Work

Phase 2 may offer a separate Observations Inbox installation that stores and presents all meeting notes without automatic interpretation. Zoom notes and Jira movement are later source adapters and are explicitly out of scope for this feature.
