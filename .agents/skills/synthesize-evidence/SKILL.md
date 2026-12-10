---
name: synthesize-evidence
description: "Synthesize source material into traceable evidence without overstating certainty. Use when reviewing notes, transcripts, conversations, decisions, or other evidence; when separating facts from interpretations; or when producing daily or weekly evidence synthesis."
metadata:
  author: "observations"
  version: "2.0.0"
---

# Synthesize evidence

## Purpose

Synthesize evidence without overstating certainty. Separate what happened from what it may mean, and preserve traceability to the source.

## Required inputs

- Bounded source material (pre-filtered slices or packets) and time window.
- Top-K related accepted items (`obs_ledger.py` packet) or prior synthesis, when available—never require reading unindexed unaffected ledger history.
- Intended cadence: `daily`, `weekly`, or `reinforcement`.

If required inputs are missing, state which input is unavailable and synthesize only the accessible material without pretending the gap is covered.

## Evidence model

Classify each candidate as one of:

- **Activity:** work performed or progress made.
- **Artifact:** a concrete reusable output.
- **Exact excerpt:** verbatim, attributable source language.
- **Signal:** notable evidence that may matter.
- **Assumption:** a plausible, falsifiable interpretation with thin or incomplete support.
- **Learning:** a pattern supported repeatedly across independent accepted evidence.
- **Insight:** an evidence-backed explanation of what is happening, why it happens, and under which conditions.
- **Decision:** an explicit commitment or operating choice informed by one or more insights.
- **Outcome evidence:** subsequent evidence that validates, refines, or contradicts an accepted claim or decision.
- **Open question:** an unresolved issue material to the work.

Never turn paraphrases into quotes. Label exact excerpts with speaker or source. Preserve minority signals and contradictions. Do not classify a repeated description as an Insight unless the evidence supports an explanatory mechanism and its scope.

## Procedure

1. Gather the relevant sources and prior accepted synthesis.
2. Deduplicate repeated material and separate independent evidence from repetition of the same source, meeting, speaker, artifact, or derived summary.
3. Extract the invariant facts: what happened, who or what is involved, and why it may matter.
4. Classify each candidate using the evidence model.
5. Assign confidence: `high`, `medium`, or `low`, with a short reason.
6. Rank candidates by novelty, evidence strength, and likely impact.
7. Separate accepted knowledge from proposed interpretations.
8. State what would strengthen, weaken, or change each important interpretation.
9. For reinforcement work, identify the accepted evidence that supports or challenges each claim and explain whether the evidence is genuinely independent.

## Cadence behavior

### Daily

- Surface what moved today.
- Produce review candidates, not a polished narrative.
- Prefer a few high-signal items over exhaustive capture.
- Do not promote assumptions, learnings, insights, or decisions without the user’s approval.

### Weekly

- Begin with the bounded `weekly-packet` of accepted in-window items and resolved Connections, inspecting raw source slices only when a high-signal decision, contradiction, or attribution question requires verification.
- Compare with the `Weekly Synthesis Index` (and the prior weekly synthesis Doc only when detailed prose materially improves comparison).
- Identify persistent, strengthening, weakening, new, and resolved patterns.
- When the calling weekly or Drumbeat package has no `validate-it` conflict requiring an intermediate re-read, support a **single-pass** structured synthesis + audience-ready narrative (`explain-it` framing preserved without altering causal logic or confidence).
- Do not merely concatenate or summarize daily reports.
- Do not propose or perform Card promotions during an ordinary weekly synthesis.

### Reinforcement

- Run only when explicitly requested, either standalone or as a companion to a weekly Observations run. Weekly synthesis is not a prerequisite.
- By default, use accepted Cards after the last completed reinforcement checkpoint to select claims that need reconsideration. An explicit replay, Card ID list, claim ID list, or date range may override the trigger set.
- Use the full relevant accepted evidence history to determine the proposal.
- Treat 1–2 independent evidence Cards as an Assumption review trigger, 3 as a Learning review trigger, and 6 total as an Insight review trigger.
- Treat thresholds as eligibility for human review, never as proof or automatic promotion.
- Pause promotion when a major contradiction remains unresolved.
- Permit an unusually strong experiment to bypass a threshold only when the proposal explains the exception.
- Propose reaffirmation, narrowing, confidence reduction, supersession, or retirement when the evidence warrants it; never apply those changes without the user’s approval.
- Mark accepted assumptions, learnings, and insights review-due six months after their last meaningful reinforcement or human review. Review-due status never changes the claim automatically.

## Output

For each material item, provide:

- **Title**
- **Classification**
- **What changed**
- **Why it matters**
- **Evidence**
- **Supporting and challenging connections**
- **Independence assessment**
- **Confidence**
- **What would change the view**
- **Status:** accepted or proposed

End with:

- Strongest pattern
- Important contradiction or weak signal
- Decisions made or needed
- Open questions
- Suggested next review
