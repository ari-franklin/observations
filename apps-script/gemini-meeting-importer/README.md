# Gemini Meeting Importer

This optional, user-owned Apps Script adds neutral Activity rows for accessible Google Docs whose names end in `Notes by Gemini`. It never reads or stores a note body. It is for a copied Observations-Lite Sheet, not the published template.

## Install and authorize

1. Open your copied Sheet and confirm it has `Cards` and `Settings` tabs with their standard headers.
2. Choose **Extensions → Apps Script**.
3. Replace the editor contents with `Code.gs` from this folder, then replace the manifest with `appsscript.json` from this folder.
4. Save the project, select `setupGeminiMeetingImporter` from the function menu, and run it once.
5. Complete Google's authorization prompts using the account that owns or can edit the copied Sheet.

Setup stores the copied Sheet ID, adds the required Settings row when it is absent, and installs one clock trigger. The trigger runs approximately every ten minutes; it is not an exact schedule. The first discovery window is the prior 24 hours. Later runs use a saved cursor and skip an already-recorded `gemini:` Card ID.

## Required Settings

Use `@setup-observations-lite` to configure the Sheet, then confirm these rows in `Settings`:

| Setting | Value |
| --- | --- |
| `source_mode` | `gemini_notes` |
| `gemini_import_enabled` | `true` |

When either value does not match, the installed trigger performs no Drive scan and writes no Cards.

## Pause without deleting history

Set the `gemini_import_enabled` Setting value to `false`. The trigger remains installed but performs no Drive scan or Cards write. Existing Cards are never removed. To stop scheduled executions entirely, run `uninstallGeminiMeetingImporter()` in the Apps Script editor.

## Diagnostics and recovery

Run `diagnoseGeminiMeetingImporter()` in the Apps Script editor to see the saved Sheet ID, cursor, failure count, and matching trigger count. If a run fails five times in a row, the account that installed the script receives an email. Fix the reported access, Sheet-header, or configuration issue, then run `runGeminiMeetingImporter()` manually once; a complete successful run resets the counter.

The script can only find Docs visible to the authorizing Google account. It cannot make an inaccessible file readable, and it never reads a Doc's contents. Use the `Source` link in an imported Activity Card to open an eligible note during Lite Review or Weekly Pulse.

## Manual test checklist

Run these checks only in a clean copied Sheet that you own. They require Google authorization and are not performed by this repository.

1. Configure `source_mode` as `gemini_notes` and run `setupGeminiMeetingImporter()`.
   Expected: `gemini_import_enabled=true`, one approximate ten-minute trigger, and no existing Cards removed.
2. Make two accessible Google Docs whose names end in `Notes by Gemini`, then run `runGeminiMeetingImporter()`.
   Expected: two Activity Cards with `gemini:` Card IDs and `Gemini Notes` as Source tab; no note body is copied.
3. Run it again, then clear the saved cursor only in the Apps Script project properties and run it once more.
   Expected: the durable Card ID lookup prevents duplicate Cards even after the cursor reset.
4. Start two manual runs as closely together as the editor allows.
   Expected: the script lock permits only one write path and creates no duplicates.
5. Set `gemini_import_enabled` to `false`, then run it. Next set `source_mode` to a value other than `gemini_notes` and run it.
   Expected: neither configuration performs a Drive scan or Cards write.
6. Remove the authorizing account's access to a matching Doc, then run the importer.
   Expected: inaccessible Docs are not imported; the script does not attempt to read their contents.
7. In a disposable copied Sheet, temporarily cause a destination failure (for example, remove a required Cards header), run the importer five times, and restore the header.
   Expected: diagnostics show five failures and the installing account receives one recovery email; one fully successful run resets the failure count.
8. Run `@run-lite-review` with a Gemini Notes source.
   Expected: it reads Settings, Cards, and Review first; selects eligible in-window Gemini Activity Cards; follows their Source links; and keeps interpretation in Review for approval.
9. Run `uninstallGeminiMeetingImporter()`.
   Expected: the importer trigger is removed and existing Cards remain.
