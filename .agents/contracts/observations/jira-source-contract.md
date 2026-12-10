# Jira source contract

## Enabled source boundary

Jira is an optional, read-only daily evidence source limited strictly to the project keys configured in `Settings!B9` (`jira_project_keys`) and enabled in `Settings!E:G`. It supplements Gemini meeting-note evidence; it does not replace it. Weekly synthesis uses accepted Jira-derived Cards through the normal Cards evidence packet and does not rerun Jira queries.

- Map Jira project keys to teams using the `jira` mapping rows in `Settings!I:K` (falling back to `Other` when unmapped).
- Never authenticate, create, update, comment on, transition, assign, watch, or otherwise mutate a Jira issue during an Observations run. Authentication repair happens outside the run and only with the user's explicit request.
- Do not query any project outside the configured project keys, even if the authenticated account can access it.
- Query Jira only for project keys that are enabled in `Settings!E:G` (or listed in `Settings!B9` when no `Jira` rows exist in `E:G`). If a key is listed in `B9` but marked `Enabled = FALSE` in `E:G`, omit it and surface the configuration conflict.

## Preflight

1. Run `acli --version`.
2. Run `acli auth status`.
3. Run the CLI in a local execution context that can read the macOS Keychain. A sandbox that cannot access Keychain may report unauthorized even when the local terminal is authenticated.
4. If either command fails, report `Jira unavailable: <reason>` in the daily changelog and continue with Drive sources only.

## Daily read procedure

1. Convert the America/Chicago daily window to explicit JQL timestamps.
2. Run this read-only native ACLI query. Use ACLI's JSON output directly; do not parse its formatted table output through the legacy `jira-jql` helper.

```bash
acli jira workitem search \
  --jql 'project in (<CONFIGURED_KEYS>) AND updated >= "<window-start>" AND updated < "<window-end>" ORDER BY updated DESC' \
  --fields 'key,status,summary' \
  --paginate \
  --json
```

3. Rank results by materiality. Read issue details only for a result that has a meaningful status/ownership/blocker/artifact change or direct relevance to an accepted card.
4. For a selected result, use:

```bash
acli jira workitem view <ISSUE-KEY> --json
```

5. Preserve issue key, URL, summary, type, current status, current assignee when available, update timestamp, and directly supported issue text.
6. Treat current status as a fact, not proof of a decision or learning. Only explicit commitment language in accessible issue content can support a decision proposal.

## Cards and deduplication

- Use the Jira issue URL as `Source link` and include the issue key in the title or exact evidence.
- A same-issue update is not automatically a duplicate: preserve it only when it provides materially new evidence beyond an accepted Card.
- Use the normal evidence/proposal rules. Jira never bypasses the user’s approval requirement for assumptions, learnings, actionable insights, decisions, or tasks.
- Changelog and comment-history analysis are out of scope until a dependable read interface exposes those fields.
