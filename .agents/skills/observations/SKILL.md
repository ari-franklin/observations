---
name: observations
description: "Review Gemini meeting notes in Google Drive for daily evidence triage or create a source-grounded weekly synthesis from accepted Cards. Use when the user asks for observations, meeting-note triage, proposed learnings or decisions, or a weekly evidence review."
compatibility: "Requires connected Google Drive and Google Sheets access. Daily Jira evidence reads require authenticated Atlassian CLI access. Weekly Studio deck creation requires a signed-in NotebookLM browser session. Google Chat remains disabled until a dependable reader is connected."
metadata:
  author: "observations"
  version: "3.2.0"
---

# Observations

Run an evidence-first review. Preserve what happened separately from what it may mean, maintain links to source material, and never turn a paraphrase into a quote.

## Scope

- Default cadence is `daily` for the current calendar day in `America/Chicago`.
- A user may explicitly request `weekly`, for example `run weekly Observations`.
- A user may explicitly request `reinforcement` as a standalone review or as a companion to weekly synthesis.
- Before classification or weekly synthesis, explicitly load and use the workspace `synthesize-evidence` skill with bounded source material, existing accepted Cards, and the matching cadence.
- Daily mode reads Gemini meeting-note Google Docs that end with the configured suffix, initially `Notes by Gemini`, plus read-only Jira activity from the enabled configured projects.
- Weekly mode reads accepted Cards first and uses linked Drive notes only as supporting context under `references/weekly-synthesis-contract.md`.
- Read Jira only under `references/jira-source-contract.md` and only for the project keys explicitly configured and enabled in `Settings!A1:K20` (`jira_project_keys` and enabled `Jira` rows in `Settings!E:G`). If no Jira project keys are configured, skip Jira cleanly; never mutate Jira. Weekly synthesis consumes the accepted Jira-derived Cards from the normal evidence packet and does not rerun Jira queries.
- Version 3.2 includes Drive and optional configured Jira/local Zoom evidence capture and reinforcement. Do not read Gmail, recordings, or disabled Google Chat.
- Load `references/onboarding-walkthrough.md` whenever the user says `"Set up Observations"` or when no canonical `Observations Cards` Sheet exists yet or `Settings!B3` is blank.
- Load `references/sheet-contract.md` before locating or updating the Cards Sheet (load `references/sheet-migration-v1-to-v2.md` **only** if `Settings!B2 == "1"`).
- Use `../../scripts/obs_run.py`, `../../scripts/obs_preflight.py`, `../../scripts/obs_zoom.py`, `../../scripts/obs_ledger.py`, `../../scripts/obs_sources.py`, and `../../scripts/obs_validate.py` as black-box CLIs when local shell is available (**never call `read_file` on `obs_*.py` or `tests/test_obs_*.py`**, skip external `gdrive`/`gdocs`/`gsheets`/`jira` `SKILL.md` manuals when `obs_run.py` succeeds, pass `--compact-stdout` / `--out <file> --summary-only`, and write explicit `A{start}:U{end}` / `A{start}:F{end}` Sheet ranges instead of `append`) so quiet checks, BM25 Top-K (`match-and-dedupe`), `weekly-packet`, and `reinforcement-packet` avoid loading full historical Sheet columns or raw transcripts into LLM context.
- Load `references/daily-review-template.md` for active `daily` classification and changelog output, and `references/jira-source-contract.md` only when Jira rows are enabled and queried.
- Load `references/weekly-synthesis-contract.md` for every `weekly` run before creating, updating, or detaching any weekly resource.
- Load `references/reinforcement-review-contract.md` whenever the user explicitly requests reinforcement, whether standalone or paired with weekly synthesis.
- Load `references/chat-receiver-contract.md` only when a supported Google Chat reader is connected and its status is changed from `disabled`.

## First-run setup and later reuse

1. Locate the single `Observations` folder and the single `Observations Cards` Sheet using the exact procedure in `references/sheet-contract.md`.
2. If neither exists (or `Settings!B3` is blank), run `references/onboarding-walkthrough.md` to confirm cadence, optional Jira project keys, optional local Zoom root (CLI only), display name (`user_name`), and team/bet mappings, then create the folder and Sheet once, populate the required `Cards`, `Connections`, and `Settings` tabs, and verify the returned URLs and IDs.
3. If exactly one valid Sheet exists, reopen and use it. Never create a per-run or per-day Sheet.
4. If more than one valid Sheet or folder is found, stop before writing and ask the user to select the canonical item.
5. Read `Settings!A1:K20` first as the single source of truth for per-user configuration, then read accepted Cards before processing sources.

## Cadence dispatch

### Daily

For `daily`, follow the daily Drive review, write and review policy, promotion ladder, connection rules, and response format below. Daily mode may add only novel, traceable activities, artifacts, and exact excerpts automatically. It may write an interpretive item or task only after the user selects that numbered proposal.

### Weekly

For `weekly`, do not enter the daily proposal flow. Follow `references/weekly-synthesis-contract.md` exactly.

1. Load `references/weekly-review-template.md` before composing the completion response.
2. Use accepted Cards in the completed weekly window as the primary knowledge set. Read Connections that touch those Cards, resolve both endpoint IDs to accepted Cards, and interpret only relationships whose direction and Card types satisfy `references/sheet-contract.md`.
3. Invoke `synthesize-evidence` with cadence `weekly` before requesting NotebookLM output.
4. Do not create, propose, accept, reject, promote, or otherwise modify Cards.
5. Do not create a `Weekly summary` Card, an index-derived Card, or a derived evidence connection.
6. Create or update only the weekly executive briefing Google Doc, applicable Studio decks for the user's configured tracks, and `Weekly Synthesis Index` row described by the weekly contract.
7. Keep `Observations Cards` and `Weekly Synthesis Index` as the two permanent NotebookLM sources. For every weekly run, add the selected high-signal raw Gemini-note Docs temporarily before considering a prior weekly briefing; raw source material takes precedence over derived weekly summaries.
8. Before detaching any temporary NotebookLM source, ask the user for confirmation in the live run. Detach removes notebook context only; it must never delete a Google Drive file.

### Reinforcement

For explicit standalone reinforcement, follow `references/reinforcement-review-contract.md` without creating weekly artifacts. If reinforcement is paired with weekly synthesis, complete the normal weekly workflow first and then follow the reinforcement contract, reusing its evidence packet where useful. Without an explicit reinforcement request, stop after the requested daily or weekly workflow and do not enter reinforcement.

## Daily Drive review

1. Search only for Google Docs that match the configured Gemini-notes suffix and are visible to the user.
2. Keep Docs whose meeting date or discovery date falls in the requested America/Chicago window.
3. Read Summary, Notes, and Transcript tabs separately. Retain the tab name with every extracted item.
4. Derive `source_date` from reliable meeting metadata or the filename; use the Doc creation/discovery time only as `discovered_date`.
5. Preserve the Drive URL for every candidate. Use a transcript speaker label only when it is explicitly present; otherwise attribute an excerpt to the named Doc or Gemini meeting notes.
6. Classify candidates as activity, artifact, quote, signal, assumption, learning, insight, decision, outcome evidence, task, or open question.
7. Prefer a quote Card when an attributable transcript statement is specific, decision-relevant, surprising, or unusually clear. Capture more high-signal quotes when the transcript supports them, but do not fragment routine conversation or create both a quote and a paraphrased duplicate of the same evidence.
8. For a quote Card, use the verbatim excerpt—not a summary—as the Title and Exact evidence. Keep the explicit attribution in Source / speaker; never use a thematic headline for a quote Card.
9. Compare material candidates only with accepted Cards. Suppress a duplicate when source URL/date/title/evidence materially overlap; do not create a suppression row.
10. Rank remaining candidates by novelty, evidence strength, and likely impact. Preserve contradictions and minority signals in the response.

## Jira evidence source

Jira is an optional, read-only daily evidence source limited strictly to the project keys configured in `Settings!B9` (`jira_project_keys`) and enabled in `Settings!E:G`. If no Jira project keys are configured or enabled, skip Jira cleanly without error. When enabled, follow `references/jira-source-contract.md` exactly: run its preflight before the bounded daily JQL query. If preflight or the query fails, continue with Drive-only evidence and report `Jira unavailable: <reason>`; never repair authentication automatically during a run. Jira issue activity can create a novel, traceable activity, artifact, or quote/exact-excerpt Card under the usual duplicate rules. Interpretive Cards and tasks still require the user's selection.

## Daily write and review policy

- Add a novel, traceable activity, artifact, or quote/exact excerpt directly to Cards.
- Render every accepted card's `Source` cell as a clickable Drive hyperlink whose visible label is the source Doc title; never store a source title as plain text when a Drive URL is available.
- Never directly add an assumption, learning, insight, decision, outcome evidence interpretation, or task.
- For every proposal, show title, type, team, what changed, why it matters, evidence links, confidence, what would change the view, and any suggested Connections with exact Card IDs and a permitted relationship.
- Present proposed items as a numbered selection list. If the client supports checkboxes, use them; otherwise ask the user to reply with the selected numbers.
- Write only selected proposals to Cards. Treat every unselected proposal as rejected immediately and keep it out of the Sheet.
- Do not add a row without traceable source evidence and a source link.

## Promotion ladder

Evidence counts trigger review; they never automatically accept, store, promote, revise, supersede, or retire a Card.

- **Evidence → Assumption:** propose an assumption when a plausible, falsifiable interpretation has 1–2 independent supporting evidence Cards.
- **Assumption → Learning:** trigger Learning review when an assumption has 3 independent accepted supporting evidence Cards, spans more than repetition of one source or moment, and has no major unresolved contradiction.
- **Learning → Insight:** trigger Insight review when a learning has 6 total independent accepted supporting evidence Cards. Promote only when the evidence also explains what is happening, why it happens, and under which conditions.
- A single mature learning may become an Insight. Multiple related learnings may also combine into a broader Insight.
- **Insight → Decision:** propose a decision only with explicit commitment language, a named owner and next step, or repeated behavior showing the approach has become an operating choice.
- **Exception:** one unusually strong piece of evidence, such as a clear experiment result, can outweigh a numeric threshold when the proposal explains the exception. Contradictory evidence can pause or reverse a promotion.
- **Approval:** assumptions, learnings, insights, decisions, and their interpretive Connections always remain proposed for the user’s approval.

## Connection rules

- Read the authoritative Card ID and relationship rules from `references/sheet-contract.md` before proposing or writing a Connection.
- Prefer connecting existing Cards before creating a new interpretive Card.
- Propose `supports`, `challenges`, or `contradicts` from evidence to the specific claim it affects.
- Use `promoted to` from the accepted lower-level claim to the newly accepted higher-level claim.
- Use `informs` from an Insight to a Decision.
- Use `validates`, `refines`, `contradicts`, or `outcome of` only when the source Card contains accepted outcome evidence.
- Connect related Cards only when the relationship is specific, useful, and supported by evidence.
- Avoid dense or speculative graphs. Shared Team, Bet, wording, or topic alone is not enough.
- Suppress duplicate Connections.
- Write only Connections belonging to proposals the user accepts.

## Daily response format

Return a concise changelog:

- sources and time window reviewed;
- activities, artifacts, and quotes added;
- strongest pattern;
- important contradiction or weak signal, when present;
- key card or most important accepted item;
- decisions captured or proposed;
- reviewed/withheld count; and
- numbered proposals, when any exist.

When nothing material emerges, say so briefly and create no new cards. If a configured source cannot be read, identify it, continue with accessible sources, and do not broaden access.

## Team labels

Read team and bet labels from `Settings!I2:K` in the user's `Observations Cards` Sheet. Use `Other` for cross-cutting work that does not match a configured team. Use an existing Bet only when the match is clear; never invent Bet tags. Keep relationships specific and avoid dense or speculative graphs.
