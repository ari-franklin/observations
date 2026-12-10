# Observations Cards Sheet contract

Load this reference before any Google Drive or Google Sheets write.

## Lifecycle

The system has exactly one durable Google Sheet named `Observations Cards` and one Drive folder named `Observations`.

## Write route

Prefer a connected Drive or Sheets write action when one is available. If the connector exposes only read actions, use the signed-in Google Drive/Sheets browser interface as the write fallback:

1. Confirm the exact folder or Sheet URL from Drive discovery before opening it.
2. Create or update only the canonical `Observations` folder and `Observations Cards` Sheet described below.
3. After every browser write, read the file back through Drive and verify the affected configuration or Cards row.
4. If neither a write action nor an authenticated browser session is available, report the Drive write gap and keep recommendations in the conversation. Do not create a local substitute or invent an ID.

1. Search Drive for exact-name folders called `Observations` and exact-name Google Sheets called `Observations Cards`.
2. For each candidate Sheet, read the `Settings` tab. A valid Observations Sheet has `A1:C1` equal to `Setting`, `Value`, `Notes` and `A2` equal to `schema_version`. Accept value `1` only as a legacy Sheet eligible for the idempotent migration below. Use value `2` for normal operation.
3. If zero valid Sheets exist, create one `Observations` folder and one `Observations Cards` Sheet inside it. Record the observed spreadsheet ID/URL and folder ID/URL in Settings rows 3-6.
4. If exactly one valid Sheet exists, reuse it regardless of the current run date. If it reports schema version `1`, run and verify the migration below before any other write. Read its Cards and Connections tabs before duplicate checks and append only accepted records.
5. If multiple valid Sheets or multiple same-name folders would make the target ambiguous, do not create another item. Ask the user to select the canonical URL, then use only that one in the current run.

## Settings tab

`Settings!A1:K20` is the single source of truth for per-user configuration (Jira project keys, Zoom root, team/bet tags, and display name). Create these rows exactly on initial setup (defaulting optional sources to blank/disabled until configured via `onboarding-walkthrough.md`):

| Range | Value |
| --- | --- |
| `A1:C1` | `Setting`, `Value`, `Notes` |
| `A2:C2` | `schema_version`, `2`, `Do not create another Observations Cards Sheet.` |
| `A3:C3` | `spreadsheet_id`, `<observed ID>`, `Stable ID of this Sheet.` |
| `A4:C4` | `spreadsheet_url`, `<observed URL>`, `Canonical Sheet URL.` |
| `A5:C5` | `folder_id`, `<observed ID>`, `Stable ID of the Observations folder.` |
| `A6:C6` | `folder_url`, `<observed URL>`, `Canonical Drive folder URL.` |
| `A7:C7` | `timezone`, `America/Chicago`, `Daily source window.` |
| `A8:C8` | `drive_notes_suffix`, `Notes by Gemini`, `Exact filename suffix for meeting-note Docs.` |
| `A9:C9` | `jira_project_keys`, blank, `Optional comma-separated read-only Jira project keys.` |
| `A10:C10` | `google_chat_status`, `disabled`, `Do not read Chat until a supported connector is approved.` |
| `A11:C11` | `last_reinforcement_card_id`, blank, `Highest accepted Card ID included in a completed reinforcement review.` |
| `A12:C12` | `last_reinforcement_reviewed_at`, blank, `Completion timestamp of the last successful reinforcement review.` |
| `A13:C13` | `zoom_local_root`, blank, `Optional local Zoom transcript root (local CLI runtimes only).` |
| `A14:C14` | `last_zoom_successful_scan_at`, blank, `Completion timestamp of the last fully processed local Zoom scan.` |
| `A15:C15` | `last_drive_notes_scan_at`, blank, `Completion timestamp of the last fully processed Gemini notes scan.` |
| `A16:C16` | `last_jira_scan_at`, blank, `Completion timestamp of the last fully processed daily Jira scan.` |
| `A17:C17` | `user_name`, blank, `Optional preferred display name for proposals and prompts.` |

Start a source configuration table at `E1:G1` with headers `Source type`, `Source ID or URL`, `Enabled`. Default row `E2:G2` = `Google Drive`, `Notes by Gemini`, `TRUE`. Add optional `Jira` rows (one per configured project key from `B9`, `Enabled = TRUE` only when configured) and an optional `Local Zoom transcripts` row (`Source ID or URL` = `B13`, `Enabled = TRUE` only when configured).

Start a team/bet mapping table at `I1:K1` with headers `Mapping type`, `Key`, `Value` (read across `Settings!A1:K50`). Supported `Mapping type` values are `team` (canonical team name + description), `jira` (Jira project key -> team), `keyword` (case-insensitive keyword -> team), and `bet` (bet label -> team/description). Preserve the user’s existing mapping values when supplied; do not invent Bet tags.

## Cards tab

Create these headers in row 1 and append one accepted item per row:

`Title | Type | Team | Source date | Source | Bet | Captured date | Exact evidence | Source / speaker | Confidence | What changed | Why it matters | What would change the view | Related cards / bets | Source tab | Discovered date | Card ID | Status | Last reinforced | Last reviewed | Review due`

Rules:

- `Title`, `Type`, `Source date`, `Source`, `Captured date`, `Source / speaker`, `Exact evidence`, `Card ID`, and `Status` are required for every accepted Card.
- For non-quote Cards, keep `Title` to **≤ 12 words (~85 chars)** in plain everyday English (no parentheticals, semicolon chains, or jargon); keep `What changed` and `Why it matters` to one short plain-English sentence each, placing ticket keys and specifics in `Exact evidence`.
- Interpretive fields may be blank only for activity, artifact, quote, or outcome-evidence Cards.
- For a quote or exact-excerpt Card, set both `Title` and `Exact evidence` to the verbatim excerpt. Do not replace the Title with a thematic summary. Put the explicit speaker or source attribution in `Source / speaker`; attribution may also appear after the quote in both fields when needed for historical consistency.
- For another Card type, set `Exact evidence` to a concise source-grounded factual summary prefixed `Factual summary:`. Never store a count, source label such as `Gemini meeting notes`, tab name, or speaker name as the evidence itself.
- When a historical import did not retain its evidence, write `Legacy import: exact evidence was not retained.` instead of `0`, a blank cell, or invented evidence. This marker is a provenance gap and never counts as promotion support.
- For a Drive source, store the source title as a clickable `HYPERLINK` to the Drive URL, not a plain-text title or an undocumented location.
- For a local Zoom source, store the exact plain-text path-and-digest form required by `zoom-transcript-source-contract.md`. Never label a local path as a Drive or remote link.
- Use `Local text transcript` or `Local text document` for explicitly selected TXT files and record the plain-text reference defined by [the local text source contract](./local-text-source-contract.md). Preserve Google Doc tab names and the scheduled Zoom source tab.
- Use `Discovered date` when it differs from the meeting/source date.
- Assign Card IDs as stored text values matching `OBS-000001`. For a new Card, use one more than the highest existing numeric suffix. Never derive a live ID from the current row number and never reuse an ID.
- Allowed Status values are `accepted`, `review due`, `superseded`, and `retired`.
- `Last reinforced`, `Last reviewed`, and `Review due` are spreadsheet date values, not display strings. They may be blank for atomic evidence and decisions.
- For an accepted assumption, learning, or insight, set `Review due` to six calendar months after the later of `Last reinforced` and `Last reviewed`.
- A review-due date never changes Status automatically. A human review must accept any status or confidence change.

## Token-efficient ledger reads and write verification

Never load all 21 columns of historical `Cards` into LLM context when bounded selection suffices:

- **CLI export & explicit-range write mode (when local shell + Sheet CLI is available):** Export `Cards` and `Connections` to temporary JSON files outside LLM context and run `.agents/scripts/obs_ledger.py` (`match-and-dedupe`, `prepare-writes`, `verify-readback`, `weekly-packet`, `reinforcement-packet`, or `filter`). Because `Cards` may contain a Google Sheets Structured Table boundary, **never** use `values.append` / `gsheets mutate append`; always write prepared rows to explicit next row ranges (`Cards!A{start}:U{end}`, `Connections!A{start}:F{end}`) via `.agents/scripts/obs_sources.py write-ledger` and verify read-back slices.
- **Connector range mode (Codex Scheduled / tool-only Sheet reads):** Read `Settings!A1:K20` first. Read compact index ranges (`Cards!A:G` and `Cards!Q:R`; plus `Cards!S:U` on reinforcement) rather than full 21-column prose rows. Fetch `H:P` only for exact source-collision rows and the `top_k <= 8` related rows returned by `obs_ledger.py` (or, if no shell is available, matching `Team`/`Bet` candidates).
- **Additive Settings rows (`A13:C17`):** On an existing schema-version-2 Sheet, initialize `A13:C17` and source rows only after verifying target cells are blank; if occupied by unexpected values, stop and ask the user rather than overwriting. Advance `B14:B16` only when run state is `complete` (`obs_preflight.py plan-watermarks`).

## Schema version 1 to 2 migration (on-demand only)

If `Settings!B2` equals `2`, skip migration completely. If `Settings!B2` equals `1`, load `.agents/contracts/observations/sheet-migration-v1-to-v2.md` (`.agents/skills/observations/references/sheet-migration-v1-to-v2.md` from `observations`) and complete its idempotent migration before any other write.

## Connections tab

Create a `Connections` tab with this exact row-1 header order:

`Connection ID | From Card ID | Relationship | To Card ID | Created date | Notes`

Rules:

- Assign Connection IDs as stored text values matching `CON-000001`. Use one more than the highest existing numeric suffix and never reuse an ID.
- `From Card ID` and `To Card ID` must reference two existing Cards. A Card must not connect to itself.
- Allowed Relationship values are `supports`, `challenges`, `promoted to`, `informs`, `validates`, `refines`, `contradicts`, `supersedes`, and `outcome of`.
- Direction is meaningful: evidence supports or challenges a claim; a source claim is promoted to a target claim; an insight informs a decision; outcome evidence validates, refines, or contradicts its target; an outcome is outcome of a decision.
- Enforce endpoint semantics before writing or using a Connection: `supports` and `challenges` run from accepted evidence to an assumption, learning, or insight; `promoted to` runs from an accepted lower-level claim to its accepted higher-level claim; `informs` runs only from an Insight to a Decision; `validates`, `refines`, and outcome-oriented `contradicts` run from accepted outcome evidence to the claim or Decision they test; `outcome of` runs from accepted outcome evidence to a Decision; and `supersedes` runs from the replacing accepted claim to the replaced claim. Reject a relationship whose endpoint types do not match its meaning rather than relabeling it as a generic association.
- Reject an exact duplicate with the same From Card ID, Relationship, and To Card ID.
- Create only specific, useful relationships supported by the accepted evidence. Never create a similarity graph or a relationship merely because two Cards share a Team or Bet.
- Connections require human approval when they accompany an interpretive proposal. Write only the Connections belonging to proposals the user accepts.

## Duplicate check

Before append, compare candidate and accepted Cards in this order:

1. Same source link plus overlapping exact evidence: duplicate.
2. Same source date, normalized title, and materially equivalent evidence: duplicate.
3. Same claimed fact with a new independent source: keep it only when it adds corroboration or contradiction worth preserving; propose a `supports`, `challenges`, or `contradicts` Connection to the specific related Card.

Do not create Card or Connection rows for duplicates, rejected proposals, raw source inventory, or low-signal candidates. A duplicate or correlated record never increases a promotion count.

## Weekly synthesis resources (v2)

The weekly skill continues to use the canonical `Observations Cards` Sheet as the sole Card store. It must not add a weekly-summary row, an index row, a derived evidence row, or a pending proposal to Cards.

On a weekly run only, use the `folder_id` and `folder_url` Settings values to locate or create exactly these sibling Drive resources inside the canonical Observations folder:

| Name | Type | Reuse rule |
| --- | --- | --- |
| `Weekly Syntheses` | Folder | Reuse exactly one exact-name folder; ask the user if ambiguous. |
| `Weekly Decks` | Folder | Reuse exactly one exact-name folder; ask the user if ambiguous. |
| `Weekly Synthesis Index` | Google Sheet | Reuse exactly one exact-name Sheet with a valid `Index` tab; ask the user if ambiguous. |

The Index Sheet has one `Index` tab. Its row-1 headers are exactly:

`Week ending | Title | Bottom line | Team takeaways | Weekly Doc | Track decks | Evidence count | Source notes reviewed` (existing workbooks with per-track deck columns keep their existing headers).

Use `Week ending` as the unique key. A rerun updates that row rather than appending a duplicate. Verify every Drive or Sheets creation and every row write by reading the created or updated item back through the connected Drive tool or signed-in browser session.

Do not add the Index URL, Doc URLs, or deck URLs to Cards. The Index is a separate trend-memory resource and never counts as accepted evidence.
