---
name: index-meeting-notes
description: "Create a lightweight meeting index in an Observations-Lite Sheet. Use when the user wants links to meeting notes for a date range, a meeting inventory, activity rows, or source-only capture without evidence extraction or interpretation."
metadata:
  author: "organization"
  version: "1.0.0"
---

# Index meeting notes

Create a traceable meeting inventory, not an evidence review.

1. Read `Settings` and `Cards` before opening sources. Follow the configured source mode and the user-supplied time period. If no period is supplied, ask for one.
2. List only meetings in scope. Prefer title, meeting date, source link, and any unambiguous organizer or attendee label available from the source.
3. Deduplicate against existing Activity rows in `Cards` using the source link first, then title and meeting date.
4. Add one Activity row per novel meeting. Preserve the source link and use a neutral label such as `Meeting indexed`; do not add a quote, summary, learning, insight, decision, connection, confidence judgment, or proposal.
5. Return a receipt with the period, meetings indexed, duplicate rows skipped, and access gaps.

If Sheets write access is unavailable, return the proposed Activity rows as a clearly labeled draft and state that no durable update occurred.

## Boundaries

- Never read a meeting body just to extract evidence or interpretation.
- Never write to `Review`.
- Never infer attendee, owner, or date values that are not present in the source metadata.
- Never describe an indexed meeting as evidence accepted by the user.
