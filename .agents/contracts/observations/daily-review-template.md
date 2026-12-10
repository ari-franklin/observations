# Daily review template

## Candidate checklist

For each candidate, capture:

| Field | Requirement |
| --- | --- |
| Title | Plain-English, concise, and specific (**≤ 12 words / ~85 chars** for non-quotes; avoid jargon chains, semicolons, and parentheticals; put caveats and ticket lists in `Exact evidence`). For a quote, use the verbatim excerpt rather than a thematic headline. |
| Classification | Activity, artifact, quote, signal, assumption, learning, insight, decision, outcome evidence, task, or open question. |
| Evidence | For a quote, the same verbatim excerpt used as its Title; otherwise a clearly marked `Factual summary:`, plus Drive link and source tab. |
| Attribution | Named transcript speaker only when explicitly shown; otherwise source Doc/Gemini notes. |
| Confidence | High, medium, or low with one short reason for interpretive candidates. |
| What would change the view | The evidence that could strengthen, weaken, or reverse the interpretation. |
| Suggested Connections | Specific From Card ID, relationship, and To Card ID tuples; never vague similarity. |

## Promotion rules

- Activity, artifact, quote: append automatically only when novel, useful, and traceable.
- Evidence → Assumption: propose when a plausible interpretation has 1–2 supporting evidence cards but remains too thin to treat as true.
- Assumption → Learning: trigger review at 3 independent accepted supporting evidence Cards, with no major unresolved contradiction.
- Learning → Insight: trigger review at 6 total independent accepted supporting evidence Cards; promote only when the evidence explains what is happening, why, and under which conditions.
- Insight → Decision: propose only with explicit commitment language, a named owner and next step, or repeated operating-default use.
- One unusually strong piece of evidence, such as a clear experiment result, can outweigh a numeric threshold. Contradictory evidence can pause or reverse a promotion.
- Counts trigger review only. Assumptions, learnings, insights, decisions, and their interpretive Connections always require the user’s approval before they are stored.
- Task: propose only when a concrete owner/action is present or the user asks to retain it.
- Open question and signal: report unless the user chooses to turn it into an accepted task or another card type.

## Ranking

Prioritize high novelty, high evidence strength, and high likely impact. Prefer a few candidates over exhaustive capture. Preserve a credible minority signal even when it does not win the overall pattern.

## Response skeleton

```text
Observations — [time window]

Reviewed [count] Drive meeting-note Docs, [count] local Zoom transcript files, and [count] Jira work items. Withheld [count] duplicate or low-signal candidates.

Added: [count] activities, [count] artifacts, and [count] quotes.
Strongest pattern: [grounded pattern].
Important tension or weak signal: [specific contradiction, or “None material.”]
Key card: [accepted-card title and link, or “None.”]
Decisions: [accepted/proposed decision summary, or “None.”]

Proposals for your review:
1. [Title]
   - Type: [type]
   - Team: [team]
   - What changed: [fact]
   - Why it matters: [grounded implication]
   - Evidence: [source link and attributable excerpt]
   - Confidence: [level and reason]
   - What would change the view: [condition]
   - Suggested Connections: [From Card ID] [relationship] [To Card ID], with one-line rationale

Reply with the proposal numbers to accept. Any number not selected is rejected and will not be written to the Sheet.
```

When no material candidates exist, return only the heading, reviewed count, withheld count, and `Nothing new worth preserving today.` Do not create a separate daily review document.
