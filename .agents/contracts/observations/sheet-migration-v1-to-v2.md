# Observations Cards Sheet migration: schema version 1 to 2

Load this reference **only** when `Settings!A2:B2` reports `schema_version = 1`. When `Settings!B2` is already `2`, skip this file completely.

## Idempotent migration procedure

1. Read and retain the complete existing `Cards` header, values, formulas, hyperlinks, formats, row order, and frozen panes.
2. Append the five lifecycle headers (`Card ID | Status | Last reinforced | Last reviewed | Review due`) to the right of `Discovered date`; never insert them among existing columns.
3. For each populated existing Card row in current row order, write a stored Card ID using `OBS-` plus its one-based sequence among populated data rows, padded to six digits (`OBS-000001`).
4. Set each existing row's `Status` to `accepted`.
5. Leave `Last reinforced`, `Last reviewed`, and `Review due` blank. Do not infer historical reinforcement or review dates.
6. Create the `Connections` tab and row-1 headers (`Connection ID | From Card ID | Relationship | To Card ID | Created date | Notes`) as defined in `sheet-contract.md`. Do not infer historical Connections from free text.
7. Add `Settings!A11:C12` (`last_reinforcement_card_id` and `last_reinforcement_reviewed_at`) as defined in `sheet-contract.md` and leave both values blank.
8. Verify that every pre-existing value, formula, hyperlink, format, row order, and frozen pane is unchanged.
9. Verify Card IDs are present, unique, and match `^OBS-[0-9]{6}$`.
10. Only after every verification passes, change `Settings!B2` from `1` to `2`.
11. Read back `Settings`, `Cards`, `Connections`, and both checkpoint settings. If verification fails, stop and report the exact mismatch; do not mark the migration complete.

When `Settings!B2` already reports `2`, do not append headers, replace IDs, recreate `Connections`, or rewrite existing rows. If a pre-amendment schema-2 Sheet lacks `A11:C12` or `A13:C16`, add only the missing rows with blank values after verifying those target cells are unused.
