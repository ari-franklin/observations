---
name: run-weekly-pulse
description: Run a bounded weekly Observations Light review. Use for a weekly signal check that writes traceable evidence to Cards and proposals to Review.
metadata:
  version: "1.0.0"
---

# Run Weekly Pulse

Use the same evidence boundary as Lite Review, but review the user-configured weekly window.

1. Read Settings, Cards, and Review first.
2. When `source_mode` is `gemini_notes`, begin with in-window `Cards` Activity rows whose `Source tab` is `Gemini Notes` and whose `Card ID` begins `gemini:`, then read only their `Source` links. Otherwise read only selected sources within the configured window; keep the source set deliberately bounded.
3. Add novel traceable quotes, activities, and artifacts to Cards.
4. Add only interpretations and proposed relationships to Review, with evidence links, confidence, and what would change the view.
5. Return the strongest supported pattern, one material contradiction if present, a receipt of durable updates, and a clearly labeled **Proposals to review now** section for every new Review item.

If sources or Sheet write access are unavailable, state the exact gap and return no misleading success claim.
