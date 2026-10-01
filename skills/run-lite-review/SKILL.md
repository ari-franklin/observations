---
name: run-lite-review
description: Run a bounded Observations Light evidence review. Use for weekday meeting-note review and write traceable evidence to Cards while queuing interpretation in Review.
metadata:
  version: "1.0.0"
---

# Run Lite Review

1. Read Settings, Cards, and Review before reading any source.
2. Follow Settings exactly for source scope and review window. When `source_mode` is `gemini_notes`, select only in-window `Cards` Activity rows with `Source tab` = `Gemini Notes` and a `Card ID` beginning `gemini:`, then open their `Source` links. Use a Drive folder or selected Docs only when Settings says so.
3. Read only the selected sources. Preserve titles, links, dates, speakers, and exact quote wording.
4. Deduplicate against accessible Cards. Add only novel, traceable quotes, activities, and artifacts to Cards.
5. Put assumptions, learnings, insights, decisions, outcome interpretations, and interpretive connections in Review with supporting evidence and uncertainty.
6. Return a concise result with two distinct sections: an evidence receipt (sources read, Cards added, skipped duplicates, and access gaps) and **Proposals to review now** (every new Review item with its supporting evidence and an invitation to approve, reject, or edit it in this chat).

Never present a paraphrase as a quote. Never write an interpretation to Cards as accepted evidence. If write access is unavailable, return a clearly labeled draft and state that no durable update occurred.
