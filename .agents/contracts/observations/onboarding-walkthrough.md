# Guided Onboarding Walkthrough (Local CLI / IDE & ChatGPT Work)

Run this interactive setup whenever a user says **"Set up Observations"**, or when no canonical `Observations Cards` Sheet exists yet, or when `Settings!B3:B6` is blank. Ask one short group of questions at a time—never overwhelm non-technical users.

`Settings!A1:K20` in the user's own `Observations Cards` Google Sheet is the single source of truth for all per-user settings (display name, Jira project keys, local Zoom root, and team/bet tags). Never assume or pre-enable another user's Jira keys, local paths, or teams.

## Step 1 — Run cadence: Manual or Automatic?
Ask the user:
- **Manual only (default):** Run whenever you ask *"Run daily Observations for today"* or *"Run weekly Observations."*
- **Automatic schedule (opt-in):**
  - **In ChatGPT Work:** After Step 5 succeeds, create a **Scheduled Task** for weekdays at **5:00 PM** (*"Run daily Observations"*) and optionally Fridays at **9:00 AM** (*"Run weekly Observations"*).
  - **In Antigravity / local CLI:** After Step 5 succeeds, use `/schedule` (or your IDE's scheduler) to enable `0 17 * * 1-5` (weekday 5:00 PM daily) and `0 9 * * 5` (Friday 9:00 AM weekly).
- Reassure them: even on a schedule, **interpretations (assumptions, learnings, insights, decisions, Connections) are never written without your explicit approval**.

## Step 2 — Which Jira board(s) or project keys? (Optional, Read-Only)
Ask:
- *"Which Jira project keys (for example your team's board key) should Observations watch for daily delivery context? Or reply `none` to skip Jira."*
- Confirm: Observations is **strictly read-only** in Jira and never creates, edits, or comments on tickets.
- Update `Settings!B9` (`jira_project_keys`, blank if `none`) and the `Settings!E:G` source rows (`Enabled = TRUE` only for explicitly chosen keys).

## Step 3 — Google Drive, Private `Observations Cards` Sheet & Display Name
- Ask for their preferred display name (optional) and record it in `Settings!B17` (`user_name`).
- Confirm their `Observations` Drive folder and `Observations Cards` Google Sheet (creating or importing from the data-free CSV templates if needed).
- Confirm their Gemini meeting-note suffix (`Notes by Gemini`) and timezone (default `America/Chicago`).
- Write `spreadsheet_id`, `spreadsheet_url`, `folder_id`, `folder_url`, and `timezone` into `Settings!B3:B7` and read them back to verify.

## Step 4 — Local Zoom transcripts (Antigravity / CLI only)
- **If in ChatGPT Work:** Skip cleanly (`zoom_local_root` stays blank and `Local Zoom transcripts` stays `FALSE` in `Settings!E:G`).
- **If in Antigravity / Codex / Claude Code / CLI:** Ask if they save local Zoom `.txt` transcripts (e.g., `/Users/<your-id>/Documents/Zoom`). If yes, verify the folder is readable (not a symlink) and record it in `Settings!B13` and `Settings!E:G` (`Enabled = TRUE`).

## Step 5 — Teams, Bets & First Smoke Test
- Ask for 1–3 team names or active focus areas/bets to seed `Settings!I2:K` (optional—can be left blank and added anytime).
- Offer to run a **first daily review for today (or yesterday)** so they can immediately see the changelog format and how numbered approval proposals work.
