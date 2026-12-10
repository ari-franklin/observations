# Weekly synthesis contract

Load this reference for every `weekly` Observations run before reading sources or creating Drive/NotebookLM resources.

## Boundary

- Weekly Observations synthesizes existing **accepted** Cards; it never proposes, creates, accepts, rejects, promotes, or modifies Cards.
- Jira is not queried during weekly synthesis. Accepted Jira-derived Cards collected by daily runs are part of the normal weekly evidence packet and follow the same provenance and confidence rules as Drive-derived Cards.
- Do not create a `Weekly summary` Card. Do not add weekly prose, index rows, or slide-deck claims back to Cards.
- Do not create V3 `Connections` records.
- The weekly Google Doc is the canonical executive status briefing: a concise, cross-team leadership readout with traceable evidence beneath it. Track-specific Studio decks are optional leadership renderings for the user's configured teams/tracks in `Settings!I:K`. The Index is lightweight trend memory, not evidence.

### Optional reinforcement companion

When reinforcement is explicitly requested alongside weekly synthesis, it is a separate companion governed by `reinforcement-review-contract.md`. It begins only after the normal weekly Doc, applicable decks, Index row, completion summary, and source-cleanup state are complete. It may reuse the completed weekly evidence packet, but it still selects default trigger Cards using the saved reinforcement checkpoint.

The statements above remain true for the weekly synthesis itself: weekly synthesis never proposes or modifies Cards or Connections. Do not blend reinforcement proposals into the canonical weekly Doc, decks, Index, or NotebookLM evidence set. When reinforcement was not explicitly requested, do not load its contract or enter its proposal flow. Standalone reinforcement does not create or update weekly artifacts.

## Weekly window

1. Default to the most recently completed Thursday-through-Wednesday period in the configured timezone (`Settings!B7`, default `America/Chicago`).
2. Label the run and all outputs with the Wednesday end date: `Week ending YYYY-MM-DD`.
3. Use Cards whose `Source date` falls within the inclusive Thursday-to-Wednesday window. Retain `Captured date` as context only; do not use it to redefine the week.
4. If the user explicitly requests a catch-up or custom range, state the exact configured timezone (`Settings!B7`, default `America/Chicago`) start and end in the Doc and final response.
5. The scheduled Wednesday 5:00 PM Central run is an explicit week-to-date exception: use Thursday through the run time on Wednesday, label it `Week ending YYYY-MM-DD`, and state that Wednesday evidence is partial. A later rerun for the same Wednesday updates the same Doc and Index row with the completed-week evidence.

### Run profile selection

Select exactly one run profile before reading weekly evidence:

- `scheduled-wednesday`: use for the Wednesday 5:00 PM Central Scheduled task. The window starts Thursday at 12:00 AM and ends at the run time. State that Wednesday is partial.
- `manual-completed`: use for an ordinary manual run when the user supplies no range. Select the most recently completed Thursday-through-Wednesday period.
- `explicit-custom`: use only when the user names a catch-up or custom range. State the exact start and end in the configured timezone.

The logical idempotency key is `weekly-observations + Wednesday end date`. A same-Wednesday rerun updates the canonical Doc, the existing Index row, and applicable deck references. It never creates a competing weekly artifact.

## Persistent Drive and NotebookLM resources

The system has one Drive folder named `Observations`, one canonical `Observations Cards` Sheet, and one long-lived NotebookLM notebook named `Observations Weekly`.

The only permanent NotebookLM sources are:

1. `Observations Cards` — accepted atomic evidence and interpretations.
2. `Weekly Synthesis Index` — compact historical trend memory.

On first weekly run, locate or create the following Drive resources inside the canonical Observations folder:

| Resource | Type | Required contents |
| --- | --- | --- |
| `Weekly Syntheses` | Drive folder | Exactly one canonical Google Doc per weekly window. |
| `Weekly Decks` | Drive folder | Optional Studio deck exports or stable Studio deck links per weekly window for configured tracks. |
| `Weekly Synthesis Index` | Google Sheet | One row per weekly window using the schema below. |

Do not create another resource when an exact-name canonical item already exists. If same-name items make a target ambiguous, stop and ask the user to identify the canonical URL.

### Index schema

Create the `Weekly Synthesis Index` Sheet with one `Index` tab and this row-1 header order (existing workbooks with per-track deck columns keep their existing headers):

`Week ending | Title | Bottom line | Team takeaways | Weekly Doc | Track decks | Evidence count | Source notes reviewed`

Append or update exactly one row per Wednesday end date. `Weekly Doc` and deck columns contain stable Drive or NotebookLM links. When a track has no accepted evidence, write `Not created — no accepted track evidence`; when a requested deck is pending or unavailable, write `Pending — <reason>` rather than a guessed link.

Add `Weekly Synthesis Index` to `Observations Weekly` as a permanent source after verifying its URL. Keep `Observations Cards` as the other permanent source. Do not add source folders, and do not assume NotebookLM follows an index hyperlink.

## Source selection

1. Build the bounded weekly evidence packet via `python3 .agents/scripts/obs_ledger.py weekly-packet` (or compact ranged Sheet reads when shell is unavailable) for accepted Cards with `Source date` in the weekly window.
2. Exclude derived weekly rollups from the primary evidence set: every `Weekly summary` Card and every legacy Card whose title begins `This week:`. These may be used only as optional historical comparison context; they never count as weekly evidence or promotion support.
3. Keep the remaining atomic Card rows, their verbatim `Exact evidence`, source links, team labels, confidence, and resolved valid Connections (`weekly-packet` automatically separates valid edges from ignored invalid/dangling edges).
4. Gather the distinct linked Gemini-note Docs for those Cards. Attach selected high-signal raw Docs by Drive link as temporary `Observations Weekly` NotebookLM sources as usual, **but keep full raw Transcript tabs out of the agent's own LLM prompt context by default**—relying on accepted Cards' verbatim `Exact evidence` plus `Summary`/`Notes` and pulling targeted raw `Transcript` slices into agent context only when `validate-it` or an attribution/contradiction check requires direct verification.
5. Select every high-signal raw Doc that fits the NotebookLM temporary-source capacity. A Doc is high-signal when it contains an explicit decision, exact excerpt, material activity or artifact, contradiction, or evidence that supports/challenges a repeated interpretation. Select at least one raw Doc for each represented team when such a Doc exists.
6. If high-signal raw Docs exceed the capacity, select in this order: explicit decisions; attributable excerpts; contradictions; evidence supporting a repeated interpretation; then the most consequential activities or artifacts. Record each omitted Doc and reason in the executive briefing. Do not substitute a derived weekly briefing for an omitted raw Doc.
7. Add the prior weekly executive briefing temporarily only after the selected raw Docs, and only if its detailed content materially improves change-over-time comparison. The Index is normally sufficient for trend context.
8. Do not treat a raw note, an unaccepted daily proposal, or a linked Doc as accepted weekly knowledge unless it is supported by the selected accepted Cards. Label material uncaptured evidence as an emerging hypothesis.

### Connection interpretation for weekly synthesis

- Treat Connections as directed, approved lineage between accepted Cards, not as additional evidence rows.
- Resolve `From Card ID` and `To Card ID` to accepted Cards. Ignore and report dangling IDs, exact duplicate tuples, self-links, unknown relationship values, and relationships whose endpoint types violate `sheet-contract.md`.
- Read `supports`, `challenges`, and `contradicts` from evidence toward the claim being evaluated. Preserve challenges and contradictions beside support instead of averaging them away.
- Read `promoted to` as lineage from a lower-level claim to its accepted higher-level claim. Do not count the lower and higher claim as two independent evidence items.
- Read `informs` only from an Insight to a Decision. It explains decision lineage; it does not prove the Decision produced an outcome.
- Read `validates`, `refines`, and outcome-oriented `contradicts` from accepted outcome evidence toward the claim or Decision tested; read `outcome of` from outcome evidence toward its Decision.
- Read `supersedes` from the replacing claim toward the replaced claim. Prefer the active replacement in current synthesis while preserving the older Card for history.
- Never infer independence from the existence or number of Connections. Apply source, meeting, speaker, artifact, duplication, and derived-summary independence rules before describing corroboration.
- Use the graph to trace evidence, surface tension, follow promotion lineage, and explain decision provenance. Weekly synthesis remains read-only and never adds, repairs, or promotes a Connection.

## Evidence packet and synthesis

Invoke `synthesize-evidence` before NotebookLM with:

```text
Cadence: weekly
Time window: Thursday YYYY-MM-DD through Wednesday YYYY-MM-DD, America/Chicago
Goal: compare, compress, and update the narrative
Primary evidence: accepted Cards in the window
Supporting evidence: selected high-signal raw Gemini-note Docs and, when helpful, the prior weekly executive briefing
```

Use the returned evidence assessment to prepare a NotebookLM prompt that requires:

1. a bottom line;
2. one- to two-sentence takeaway for every represented team, covering what was learned, supporting evidence, and what is next;
3. what changed and meaningful progress;
4. patterns, tensions, minority signals, and strengthened or challenged assumptions;
5. decisions made or needed, with missing decisions identified as a gap rather than invented;
6. evidence and confidence;
7. enterprise implications; and
8. what to prove or watch next.

Use these defaults unless the user requests alternatives:

```text
Audience: leadership
Desired outcome: inform and align
Depth: standard
Evidence level: key evidence with traceability
Tone: clear, grounded, practical, slightly contrarian
```

Preserve facts, causal logic, tradeoffs, confidence, and uncertainty. NotebookLM may change emphasis for leadership but must not manufacture quotes, claims, decisions, or certainty.

### NotebookLM run prompt

After `synthesize-evidence` produces the bounded weekly assessment, adapt the following prompt by replacing all bracketed values. Keep the source set selected in the NotebookLM Sources panel; do not rely on folder links or inactive sources.

```text
Create a leadership weekly synthesis for [Thursday YYYY-MM-DD through Wednesday YYYY-MM-DD, America/Chicago].

Use accepted Cards in this date range as the acceptance boundary and the selected high-signal raw Gemini-note Docs as the factual evidence layer. Use raw transcripts to verify wording, attribution, sequence, and nuance. Do not treat unaccepted proposals, old Cards outside the date window, or this instruction as evidence.

Use the Connections tab only as directed, approved lineage between accepted Cards. Resolve both Card IDs before using a row. A Connection is not another piece of evidence and does not establish independence. Respect relationship direction and endpoint meaning: evidence supports/challenges/contradicts a claim; a lower-level claim is promoted to a higher-level claim; an Insight informs a Decision; accepted outcome evidence validates/refines/contradicts a claim or Decision and is outcome of a Decision; a replacement supersedes an older claim. Ignore and flag dangling, duplicate, self-referential, unknown, or type-incompatible Connections. Preserve conflicting evidence and do not infer promotion from connection counts.

Audience: [leadership]
Desired outcome: [inform and align]
Depth: [standard]
Evidence level: [key evidence with traceability]
Tone: [clear, grounded, practical, slightly contrarian]

Write an executive status briefing with these sections, in this order:
1. Bottom line
2. Team takeaways — one to two sentences per represented team: what was learned, supporting evidence, and what is next
3. Progress and delivery status
4. Key tensions, risks, minority signals, and assumptions — distinguish accepted knowledge from emerging hypotheses
5. Decisions made or needed — name a gap when no decision is logged; do not invent a commitment
6. Enterprise implications and next proof points
7. Evidence and confidence
8. Source roster — include all selected sources and intentional omissions

Preserve contradictions and uncertainty. Never manufacture a quote, evidence card, decision, owner, date, or causal claim. Do not recommend adding or promoting Cards.
```

Use the same evidence, logic, uncertainty, and decision gaps when configuring the Studio deck. The deck may simplify emphasis for leadership but must not become a separate interpretation.

## Canonical executive briefing Doc

Create or update one Google Doc in `Weekly Syntheses`:

```text
Weekly briefing: [main shift] — Week ending YYYY-MM-DD
```

For a quiet week use:

```text
Weekly briefing: limited movement — Week ending YYYY-MM-DD
```

Write it as an executive status briefing: lead with the decision-relevant bottom line, then make progress, constraints, decisions, and next proof points easy to scan. Keep the full evidence and source roster in the final sections so the document remains auditable without reading like a research memo.

The Doc must contain these sections in order:

```text
Run parameters
Bottom line
Team takeaways
Progress and delivery status
Key tensions, risks, and minority signals
Decisions made or needed
Enterprise implications and next proof points
Evidence and confidence
Source roster
```

The source roster names every source used, links it, records the accepted Card count, and identifies intentional omissions. A quiet week still creates the Doc with evidence reviewed, near-misses, open questions, and what to watch next.

For the same Wednesday end date, update the existing Doc rather than creating a duplicate.

## Studio decks

Use the `Observations Weekly` NotebookLM Studio panel to create optional leadership slide decks from the completed weekly source set and synthesis instructions for the user's configured teams/tracks in `Settings!I:K`.

- Each deck leads with the selected track's bottom line and covers its change, evidence, uncertainty, decisions, and next steps. It must not borrow or imply evidence from other tracks.
- Prefer a detailed deck when the result will be read asynchronously; use presenter slides only when the user explicitly asks for a speaking aid.
- Store exported decks in `Weekly Decks` when an export format is available. Otherwise record the stable NotebookLM deck links in their matching Index columns and include them in the weekly response.
- For a rerun, replace or regenerate the existing deck for the same track and weekly window only when NotebookLM supports it. Never keep competing decks for a track/week pair.
- A quiet track does not receive a deck; record the reason in the Index.

## NotebookLM capability preflight

Before attempting a weekly run, verify in the signed-in browser that the user can open the long-lived `Observations Weekly` notebook and has edit access.

1. Confirm the two permanent sources are visible: `Observations Cards` and `Weekly Synthesis Index`.
2. Confirm the source panel can add and remove a Drive file without deleting the Drive file.
3. Confirm the Studio panel exposes Slide Deck creation.
4. If any check fails, do not claim that NotebookLM orchestration is available. Continue only through the canonical Google Doc step and label the outcome `NotebookLM output pending — <specific failed check>`.
5. Do not use an undocumented NotebookLM API, inject browser credentials, or create a local substitute for a missing Drive or Studio capability.

## Manual run sequence

1. State the completed Thursday–Wednesday window and read the accepted Cards.
2. Locate or create the three weekly Drive resources and the long-lived notebook. Verify URLs before writing.
3. Ensure Cards and Index are the only permanent notebook sources.
4. Select and add temporary high-signal raw Gemini-note Docs first, then any justified prior executive briefing under the source-selection rules.
5. Run `synthesize-evidence` in weekly mode and draft or update the canonical Google Doc.
6. Request the NotebookLM source-grounded synthesis and create the applicable track Studio decks.
7. Update the single Index row for the week with title, bottom line, team takeaways, links, evidence count, and source-note count.
8. Report the Doc and track-deck links, reviewed evidence count, source count, material contradiction or limitation, and any pending state.
9. Before removing temporary notebook sources, ask the user: `The weekly synthesis is complete. May I detach the temporary sources from NotebookLM? This will not delete the underlying Google Drive files.`
10. After the user confirms, remove only the selected temporary sources from the NotebookLM Sources panel. Verify that the Drive file URLs still open and that `Observations Cards` and `Weekly Synthesis Index` remain present. Never delete, trash, move, or alter the underlying Drive files.
11. If the user does not confirm cleanup, leave the temporary sources connected and report `Cleanup pending — temporary notebook sources retained` in the weekly completion note.

## Rerun and failure rules

- **Same weekly window:** update the canonical Doc and existing Index row; regenerate or replace the deck only if available. Do not duplicate artifacts.
- **No accepted Cards:** make a quiet-week Doc and deck. Keep the Index row with zero evidence count.
- **Source note unavailable:** continue with available Cards and sources; record the gap and avoid unsupported precision.
- **NotebookLM unavailable, over capacity, or unable to generate a deck:** create or update the Doc with `NotebookLM output pending`; do not claim a completed deck; leave the deck index value blank or `Pending — <reason>`.
- **Index write fails:** preserve the Doc and any deck, report the index gap, and do not claim long-lived notebook memory was updated.
- **Temporary cleanup cannot be confirmed:** retain the temporary notebook sources and report that cleanup remains pending. Never delete a Drive file to work around the issue.

## Manual acceptance checklist

Before declaring V2 ready, perform these checks with a non-destructive test week:

1. Confirm a Monday run chooses the immediately preceding Thursday–Wednesday window in `America/Chicago`.
2. Confirm only accepted Cards in that window are treated as primary knowledge.
3. Confirm `Observations Cards` and `Weekly Synthesis Index` are the only permanent NotebookLM sources.
4. Confirm a source-capacity test records omitted raw notes and the rationale.
5. Confirm the weekly Doc contains every required section and source roster.
6. Confirm the Studio deck uses the same evidence and uncertainty as the Doc.
7. Confirm a rerun updates the same Wednesday-keyed Index row and does not create duplicate Doc or deck artifacts.
8. Confirm a quiet week makes a Doc and reports a zero evidence count.
9. Confirm a failed Studio deck is recorded as pending rather than completed.
10. Confirm temporary-source cleanup asks the user before detachment and leaves the original Drive files unchanged.
11. Confirm the evidence packet resolves Connection endpoints, rejects type-incompatible relationships, preserves challenges and contradictions, and never counts a Connection as independent evidence.
