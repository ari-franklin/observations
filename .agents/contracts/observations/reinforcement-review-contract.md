# Reinforcement review contract

Load this reference only when Alex explicitly requests reinforcement. Supported examples are `Run an Observations reinforcement review.` and `Run weekly Observations with reinforcement review.`

## Boundary

- Reinforcement is a standalone cadence. It may run at any time or as a separate companion after weekly synthesis; weekly synthesis is not a prerequisite.
- The ordinary weekly Google Doc, decks, Index, NotebookLM sources, and cleanup behavior remain unchanged.
- A reinforcement review may propose Card and Connection changes, but it never writes them without Alex's current-run approval.
- Do not use a weekly Doc, deck, Index row, raw unaccepted source, or prior rejected proposal as accepted evidence.
- Do not enter this cadence when Alex requests only an ordinary weekly synthesis.

## Preconditions

1. Load `sheet-contract.md` and locate the one canonical Observations Cards Sheet.
2. Verify `Settings!B2 == 2` (load `sheet-migration-v1-to-v2.md` and migrate only if `Settings!B2 == 1`).
3. Read `last_reinforcement_card_id` and `last_reinforcement_reviewed_at` from Settings.
4. If this request also includes weekly synthesis, complete the normal weekly run first and reuse its evidence packet where useful. Otherwise, do not create weekly artifacts.
5. Build the bounded trigger, review-due, and connected-history subgraph via `python3 .agents/scripts/obs_ledger.py reinforcement-packet` so unaffected historical claims are not loaded into LLM context while every affected claim retains its complete accepted supporting/challenging history.
6. Invoke `synthesize-evidence` with cadence `reinforcement`.

## Trigger set and evidence horizon

- By default, use accepted atomic evidence whose Card ID numeric suffix is greater than `last_reinforcement_card_id` to determine which existing assumptions, learnings, insights, or decisions need reconsideration.
- If the checkpoint is blank, use every accepted Card as the initial trigger scan. Alex may instead explicitly request replay, exact Card IDs, exact claim IDs, or a date range.
- Use explicit Connections, exact Card IDs, Team, Bet, source provenance, and evidence meaning to identify affected claims.
- When an obvious relationship is missing, propose it; do not silently count or write it.
- Include accepted assumptions, learnings, and insights whose six-month review is due even when no new Card affects them.
- For every affected claim, evaluate all relevant accepted historical evidence and Connections, not only the trigger Cards.
- New evidence since the last completed review determines what needs another look. Full accepted history determines what we currently believe.
- If no trigger Card materially affects an existing claim and no claim is review-due, return a quiet completed review with no Card or Connection proposals or writes.

## Checkpoint rules

- `last_reinforcement_card_id` is the highest accepted Card ID included in the completed trigger scan. `last_reinforcement_reviewed_at` is the completion timestamp.
- Do not advance either setting while proposals await Alex's disposition, or when the review, write, or verification is interrupted or fails.
- After Alex accepts or rejects the presented proposals and every accepted write verifies successfully, advance the checkpoint even when all proposals were rejected.
- A quiet review completes immediately and advances the checkpoint without requiring a response.
- Set the Card-ID checkpoint to the greater of its current value and the highest accepted Card ID scanned. Never move it backward.
- An explicit replay or bounded override may reconsider older evidence but does not reduce the checkpoint. It advances the checkpoint only if the completed scan also includes a higher accepted Card ID.
- A later run in the same week therefore scans only higher Card IDs by default while still judging affected claims against full accepted history.

## Independence and count rules

Count evidence only when it is accepted, atomic, traceable, and genuinely independent enough to add corroboration or contradiction.

Do not count the following as independent reinforcement:

- repeated excerpts or summaries from the same meeting;
- a weekly Doc, deck, Index row, or other derived synthesis;
- copied language from the same artifact;
- duplicate Cards;
- several Cards that merely repeat one speaker's unsupported assertion; or
- an unaccepted proposal.

Record the counted Card IDs and the independence rationale in every promotion proposal.

## Review triggers

- **Assumption review:** 1–2 independent accepted supporting evidence Cards.
- **Learning review:** 3 independent accepted supporting evidence Cards.
- **Insight review:** 6 total independent accepted supporting evidence Cards.
- Counts create eligibility for review only. They never prove or automatically change a claim.
- Pause promotion when a major contradiction remains unresolved.
- An unusually strong experiment may bypass a threshold only when the proposal names the experiment, explains its strength, and marks the exception for Alex's approval.
- An Insight must explain what is happening, why it happens, and under which conditions. Repetition without a supported mechanism remains a Learning.
- A single mature Learning may become an Insight. Several related Learnings may also combine into a broader Insight.

## Six-month human review

- Evidence never expires or disappears automatically.
- An accepted Assumption, Learning, or Insight is review-due six calendar months after the later of Last reinforced and Last reviewed.
- Review-due status triggers a proposal; it never automatically changes confidence, classification, or status.
- A material contradiction may trigger an earlier review.
- Human review may reaffirm, narrow, lower confidence, supersede, or retire the claim.
- An accepted reaffirmation or material reinforcement updates the applicable lifecycle dates and sets the next Review due date six calendar months later.

## Proposal types

The review may propose:

- create Assumption;
- promote Assumption to Learning;
- promote Learning to Insight;
- connect Insight to Decision;
- reaffirm or narrow a claim;
- reduce confidence;
- supersede or retire a claim;
- add a specific Connection; or
- record accepted outcome evidence that validates, refines, or contradicts a claim or Decision.

Prefer connecting or updating an existing claim over creating a duplicate. A promotion creates the newly accepted higher-level Card and a `promoted to` Connection; preserve the lower-level Card for traceability and mark it `superseded` only when Alex explicitly accepts that status change.

## Proposal format

Return a concise reinforcement result. When paired with weekly synthesis, place it after the normal weekly completion summary:

```text
Reinforcement review — YYYY-MM-DD HH:MM

Claims reconsidered: [count]
Review-due claims: [count]
Quiet review: [Yes/No]
Checkpoint before: [Card ID or blank]
Trigger Cards scanned: [Card IDs or None]
Checkpoint after completion: [Card ID or unchanged]

Proposals for Alex's review:
1. [Title]
   - Proposed change: [create/promote/reaffirm/narrow/reduce confidence/supersede/retire/connect]
   - Current Card: [Card ID and title, or New]
   - Resulting type/status: [type and status]
   - New-evidence trigger: [accepted Card IDs and source links, review-due reason, or explicit override]
   - Full evidence packet: [supporting and challenging Card IDs and source links]
   - Independence assessment: [why counted evidence is independent]
   - Contradictions or boundaries: [material contradiction, scope, or None]
   - Confidence: [high/medium/low and reason]
   - What would change the view: [condition]
   - Proposed Connections: [exact From Card ID, relationship, To Card ID tuples]

Reply with the proposal numbers to accept. Any number not selected is rejected and will not be written.
```

For a quiet review, omit the numbered proposal block and say `No claim changed enough to warrant a proposal.`

## Approval and write sequence

1. Present every proposal before any Card, lifecycle, status, confidence, or Connection write.
2. Wait for Alex to select proposal numbers.
3. Treat every unselected proposal as rejected and perform no write for it.
4. Re-read the affected Card rows and Connections immediately before writing, and run `obs_ledger.py prepare-writes --approved-by-user` to allocate monotonic IDs and validate Connection endpoint types.
5. For each selected proposal, write only the specified Card fields and Connections.
6. Verify every written Card and Connection against read-back values via `obs_ledger.py verify-readback` (confirming IDs, values, dates, links, and relationships).
7. If any write or verification fails, stop, report the partial state exactly, do not claim the proposal completed, and do not advance the checkpoint.
8. After all proposals have been explicitly accepted or rejected and all accepted writes verify, update both checkpoint settings and read them back. If every proposal was rejected, still advance to the highest scanned Card ID.

For a quiet review, skip the approval wait, update both checkpoint settings after the scan completes, and verify them. An abandoned or approval-pending review remains incomplete and leaves both settings unchanged.

## Initial rollout and graduation

- Run reinforcement only on demand at first.
- Replay three historical intervals before considering default activation: one expected promotion, one material contradiction, and one quiet interval. Also test two completed runs within one week and one interrupted run.
- Complete four to six useful on-demand reviews before proposing that reinforcement run by default each week.
- Making reinforcement default requires a separate approved change. Writes remain approval-gated in every mode.
