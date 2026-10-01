---
name: setup-observations-lite
description: Configure a copied Observations-Lite Google Sheet for a user. Use for initial setup, source selection, or behavior changes. Write only Settings.
metadata:
  version: "1.0.0"
---

# Set up Observations-Lite

Use the user's copied Observations-Lite Sheet as the configuration source of truth.

1. Confirm the user connected Google Drive and selected the Google account that can open the copied Sheet.
2. Read the Settings tab. Do not inspect meeting notes, create Cards, or infer a source choice.
3. Ask the user to choose Gemini Notes (recommended), a Drive folder, or selected Docs; confirm review window and optional team context.
4. Write only the user's explicit choices to Settings: `source_mode`, `source_scope`, `review_window`, `team_context`, `auto_capture`, and `approval_required`. When Gemini Notes is selected, explain that the optional importer is installed separately and controls `gemini_import_enabled`.
5. Confirm what was saved and tell the user they can run Lite Review next.

If the Sheet cannot be updated, return the exact Settings values as a draft and explain the missing access. Do not claim setup was saved.
