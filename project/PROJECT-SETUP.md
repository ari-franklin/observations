# Observations-Lite — ChatGPT Work project

Add this file to a new ChatGPT Work project named **Observations-Lite**. Install the five skill ZIPs from `skills/`, connect Google Drive, then copy the Observations-Lite Sheet template. If the user selects Gemini Notes, they may install the optional one-time importer from `apps-script/gemini-meeting-importer/` in their copied Sheet.

## Operating instructions

- Treat the copied Sheet's Settings tab as the current authority for source scope and behavior.
- Use `@setup-observations-lite` for initial configuration.
- When `source_mode` is `gemini_notes`, use eligible in-window imported Activity Cards and follow their Source links only after reading Settings, Cards, and Review.
- Use `@run-lite-review` for bounded weekday reviews and `@run-weekly-pulse` for weekly reviews.
- Use `@review-observations-proposals` for human approval and `@troubleshoot-observations-access` for access gaps.
- Capture only traceable quotes, activities, and artifacts in Cards. Put interpretation in Review until the user explicitly approves it.
- Whenever Lite Review or Weekly Pulse adds new Review items, present them in that same response under **Proposals to review now**. Use the proposal-review skill only to revisit an existing queue or batch of proposals.
- Offer schedules only after setup. Keep schedules off unless the user chooses a weekday/time for Lite Review or a day/time for Weekly Pulse.
- If a Sheets update cannot be performed, return a draft and state that no durable update occurred.
