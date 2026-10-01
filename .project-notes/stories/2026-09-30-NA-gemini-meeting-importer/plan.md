# Gemini Meeting Importer Implementation Plan

> **Generated:** 2026-10-01
> **Design:** [design.md](./design.md) (authoritative product decision record)
> **Implementation instruction set:** `prompts/2026-10-01-gemini-meeting-importer.md` (updated before this plan to require the shipped Sheets scope)
> **Source reference:** `reference/gemini-to-notion-source/` (research only; never package or deploy it)
> **Planner agent:** Codex
> **Phases:** 4 sequential phases

> **Amendment (2026-10-01):** Builder Phase 0 found that the original Phase 1 asserted runtime importer files that original Phase 2 created. The importer work is now part of Phase 1 so every phase can finish green.
> **Source:** Build validation
> **Phases affected:** 1 and 2

> **Amendment (2026-10-01):** Release audit found that the shipped importer used the Drive creation time for every `Source date`, despite the approved filename-derived-date contract. Add a dedicated amendment phase with an executable parser regression test before repeating release audit.
> **Source:** Release audit
> **Phases affected:** 3.5 and 4

## Execution rules

- If repository or Sheet reality diverges from the REASONS prompt, amend `prompts/2026-10-01-gemini-meeting-importer.md` first; then amend this plan and code. Never change `design.md` unless product scope changes.
- Do not modify the published Sheet, create an Apps Script project, authorize scopes, install a trigger, or send email during repository work.
- The importer is source metadata only. It must never read a Google Doc body.
- Best-practice basis: Apps Script installable triggers may be created programmatically; `everyMinutes(10)`, `LockService`, `PropertiesService`, and batched Sheets I/O are supported patterns.

## Quality gates

```sh
npm run test
npm run typecheck
npm run lint
npm run build
```

Every phase ends only when the applicable tests pass. Git is off-limits: print suggested commits only; never execute Git write commands.

## Phase 1 — Runtime importer and package boundary [L] ✅

1. Write failing package tests in `src/project-kit.test.ts` and `src/skill-package.test.ts`. The expected standard skill list is exactly the five retained skills; assert that the archive contains the importer source, manifest, and setup guide but never the research reference.

```ts
const expectedSkills = [
  'setup-observations-lite',
  'run-lite-review',
  'run-weekly-pulse',
  'review-observations-proposals',
  'troubleshoot-observations-access',
]

expect(entries).toContain('observations-lite-project-kit/apps-script/gemini-meeting-importer/Code.gs')
expect(entries).toContain('observations-lite-project-kit/apps-script/gemini-meeting-importer/appsscript.json')
expect(entries).toContain('observations-lite-project-kit/apps-script/gemini-meeting-importer/README.md')
expect(entries).not.toContain('observations-lite-project-kit/skills/index-meeting-notes.zip')
expect(entries.some((entry) => entry.includes('gemini-to-notion-source'))).toBe(false)
```

2. Change `scripts/build-project-kit.mjs` to package only the retained skills and the new runtime importer, while keeping the reference directory outside the archive.

```diff
 const skillsDir = resolve(root, 'skills')
+const importerDir = resolve(root, 'apps-script', 'gemini-meeting-importer')
 ...
 cpSync(resolve(root, 'project'), join(stagingDir, 'project'), { recursive: true })
 cpSync(resolve(root, 'skills', 'README.md'), join(stagingDir, 'skills', 'README.md'))
+cpSync(importerDir, join(stagingDir, 'apps-script', 'gemini-meeting-importer'), { recursive: true })
 ...
   if (!entry.isDirectory()) continue
+  if (entry.name === 'index-meeting-notes') continue
```

3. Continue Phase 1 by creating the portable runtime artifacts below. Do not run phase quality gates until these artifacts, the package tests, and the packager change are all present.

### Runtime importer work (continues Phase 1)

1. Create `apps-script/gemini-meeting-importer/appsscript.json` with no Notion or external-request scope:

```json
{
  "timeZone": "America/Chicago",
  "exceptionLogging": "STACKDRIVER",
  "runtimeVersion": "V8",
  "oauthScopes": [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/script.scriptapp",
    "https://www.googleapis.com/auth/script.send_mail",
    "https://www.googleapis.com/auth/userinfo.email"
  ]
}
```

2. Create `apps-script/gemini-meeting-importer/Code.gs`. Port only Drive discovery, the 24-hour first cursor, `meetingKey`/title/date parsing, script lock, trigger installation, and fifth-failure notification from the research artifact. Replace every Notion, recording-upload, document-content, and `UrlFetchApp` function with the following Sheets-only contract:

```js
var CARDS_HEADERS = ['Title', 'Type', 'Team', 'Source date', 'Source', 'Captured date', 'Source / speaker', 'What changed', 'Source tab', 'Discovered date', 'Card ID', 'Status'];
var SETTINGS_HEADERS = ['Setting', 'Value'];
var NOTES_SUFFIX = 'Notes by Gemini';
var NOTES_MIME = MimeType.GOOGLE_DOCS;
var RUN_FUNCTION = 'runGeminiMeetingImporter';
var MAX_FAILURES = 5;

function runGeminiMeetingImporter() {
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(10000)) return;
  try {
    var target = openConfiguredSheet_();
    var settings = readSettings_(target.getSheetByName('Settings'));
    if (settings.gemini_import_enabled !== 'true' || settings.source_mode !== 'gemini_notes') return;
    importNewNotes_(target, settings);
    props_().deleteProperty('failure_count');
  } catch (error) {
    recordFailure_(error);
    throw error;
  } finally {
    lock.releaseLock();
  }
}
```

3. In the same file, implement these non-negotiable helpers before wiring discovery: `setupGeminiMeetingImporter`, `pauseGeminiMeetingImporter`, `uninstallGeminiMeetingImporter`, `diagnoseGeminiMeetingImporter`, `readSettings_`, `ensureImportEnabledSetting_`, `headerMap_`, `existingCardIds_`, `findGeminiNotesDocs_`, `parseMeetingMetadata_`, `appendActivity_`, `recordFailure_`, and `installSingleTrigger_`. Each must fail with the missing header/tab name; never use fixed columns. `appendActivity_` must set only the approved twelve Card fields and must not call `DocumentApp`, `UrlFetchApp`, or any function that reads document content.

```js
function appendActivity_(cards, headers, settings, file) {
  var row = Array(headers.length).fill('');
  var set = function (name, value) { row[headers[name]] = value; };
  var meta = parseMeetingMetadata_(file.getName(), file.getDateCreated());
  set('Title', meta.title); set('Type', 'Activity'); set('Team', settings.team_context || '');
  set('Source date', meta.sourceDate); set('Source', file.getUrl());
  set('Captured date', new Date()); set('Source / speaker', 'Gemini Notes');
  set('What changed', 'Meeting indexed'); set('Source tab', 'Gemini Notes');
  set('Discovered date', file.getDateCreated()); set('Card ID', 'gemini:' + file.getId());
  set('Status', 'accepted'); cards.appendRow(row);
}
```

4. Run a manual Apps Script code review against the acceptance matrix: suffix and MIME exactness; settings before Drive scan; a script lock; durable `Card ID` lookup before each append; cursor advances only after append; failure counter reset only after complete success; fifth failure email; single 10-minute trigger. Do not install it.

4. Run `npm run test -- --run src/project-kit.test.ts src/skill-package.test.ts`. Expected: PASS. If the ZIP contains the reference directory, fix the packager rather than weakening the assertion.

5. Run the Phase 1 quality gates: `npm run lint`, `npm run typecheck`, `npm run test`, and `npm run build`. Expected: all pass.

#### Suggested commit message
```text
feat: add Sheets-bound Gemini meeting importer package
```

#### Context checkpoint

If context is approaching capacity, start a new Codex thread and resume at Phase 2 using this plan.

## Phase 2 — Installation, skill, and product language [M] ✅

1. Create `apps-script/gemini-meeting-importer/README.md` with copy/paste setup, authorization, the required Settings row, pause, diagnostics, uninstall, five-failure recovery, access limitation, and a manual test checklist. It must state that initial discovery is 24 hours and the clock trigger is approximate, not exact.

```md
## Pause without deleting history

Set the `gemini_import_enabled` Setting value to `false`. The trigger remains installed but performs no Drive scan or Cards write. Existing Cards are never removed. To stop scheduled executions entirely, run `uninstallGeminiMeetingImporter()` in the Apps Script editor.
```

2. Delete `skills/index-meeting-notes/`. Update the retained setup and review skills so Gemini mode begins with eligible in-window imported Activity Cards and follows their Source links. Preserve Settings/Cards/Review-first reading and Review-only interpretation.

```md
When `source_mode` is `gemini_notes`, select only in-window `Cards` rows whose `Type` is `Activity`, `Source tab` is `Gemini Notes`, and `Card ID` begins `gemini:`. Open each selected `Source` link only after reading Settings, Cards, and Review.
```

3. Replace all six-skill/manual-index wording in `README.md`, `skills/README.md`, `project/PROJECT-SETUP.md`, `template/README.md`, `docs/technical-reference.md`, `src/content.ts`, `src/App.tsx`, and `src/App.test.tsx` with the one-time importer path and five skills. Document the template contract but do not alter the live Sheet.

```ts
export const skillGuide = [
  ['@setup-observations-lite', 'Sets up your Sheet and optional Gemini note importer.', 'Once when you install.', 'Keeps your source choices in one place.'],
  ['@run-lite-review', 'Reviews linked meeting sources and saves traceable evidence.', 'On weekdays or a lighter rhythm.', 'Keeps useful details ready to revisit.'],
  ['@run-weekly-pulse', 'Finds supported weekly patterns and proposals.', 'Once a week.', 'Helps you step back.'],
  ['@review-observations-proposals', 'Lets you approve, reject, or edit proposed interpretations.', 'When ready.', 'You remain the decision maker.'],
  ['@troubleshoot-observations-access', 'Explains a blocked source or Sheet update.', 'Only when needed.', 'Finds the smallest safe next step.'],
] as const
```

#### Suggested commit message
```text
docs: replace manual Gemini indexing with importer setup
```

#### Context checkpoint

If context is approaching capacity, start a new Codex thread and resume at Phase 3 using this plan.

## Phase 3 — Automated and manual verification [M] ✅

1. Add static importer assertions to `src/project-kit.test.ts`: reject `Notion`, `notion.com`, `UrlFetchApp`, `DocumentApp`, and every former manual-index package entry; require Cards mapping names, `gemini_import_enabled`, `everyMinutes(10)`, lock, durable Card ID, and the five-failure limit.

```ts
const importer = readFileSync(resolve(process.cwd(), 'apps-script/gemini-meeting-importer/Code.gs'), 'utf8')
for (const required of ['gemini_import_enabled', 'gemini:', 'LockService.getScriptLock()', 'everyMinutes(10)', 'MAX_FAILURES = 5']) {
  expect(importer).toContain(required)
}
for (const forbidden of ['Notion', 'notion.com', 'UrlFetchApp', 'DocumentApp']) {
  expect(importer).not.toContain(forbidden)
}
```

2. Run all four quality gates. Expected: all pass. On failure, fix only the failure and rerun the complete gate set.

3. Perform the documented user-owned clean-copy manual test: two matching Docs; rerun; property reset; concurrent invocation; disabled switch; changed source mode; inaccessible source; forced repeated destination failure; Lite Review evidence/Review boundary. Record observed result without claiming installation, email, or external Sheet changes were automated by the repository.

#### Suggested commit message
```text
test: verify Gemini importer packaging and boundaries
```

#### Context checkpoint

If context is approaching capacity, start a new Codex thread and resume at Phase 4 using this plan.

## Phase 3.5 — Source-date contract amendment [S] ✅

1. Add a pure `parseMeetingMetadata_` helper to `apps-script/gemini-meeting-importer/Code.gs`. It must remove the exact Notes by Gemini suffix, derive the title, and parse the established filename timestamp forms `YYYY/MM/DD HH:MM TZ` and `YYYY_MM_DD HH_MM TZ`. Map EDT, EST, CDT, and CST to their numeric offsets. When the filename has no valid timestamp, retain the document creation time as `Source date`.
2. Change the Activity writer to use `parseMeetingMetadata_(file.getName(), file.getDateCreated())` for both Title and Source date. Preserve every other approved Card field and do not read document content.
3. Add an executable Vitest regression assertion that evaluates only this pure helper and proves both the filename-derived timestamp and fallback behavior.
4. Run the four quality gates. Expected: all pass.

#### Suggested commit message
```text
fix: derive Gemini meeting date from filename
```

#### Context checkpoint

After this amendment phase, repeat the Phase 4 release audit.

## Phase 4 — Release audit [S] ✅

1. Re-read `design.md`, the REASONS prompt, and the generated ZIP. Confirm every design failure mode and accepted limitation has a code, documentation, or manual-test disposition.
2. Confirm `reference/gemini-to-notion-source/` is tracked as reference-only but absent from the ZIP, and no external operation was performed.
3. Print, do not run, this final commit suggestion:

```text
feat: add optional Gemini meeting importer
```

#### Context checkpoint

If context is approaching capacity, start a new Codex thread and reference this plan before any release follow-up.
