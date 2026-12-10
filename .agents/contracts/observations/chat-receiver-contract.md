# Google Chat receiver contract

## Version 1 status

`google_chat_status` must remain `disabled`. Version 1 must make no Google Chat search, read, export, browser automation, API, or connector call.

## Deferred adapter

The planned adapter is the locally installed `google-chat-readonly` Codex plugin. It exposes only these read-only tools:

```text
read_recent_approved_google_chat({ since?, limit_per_space? })
search_approved_google_chat({ query, since?, limit_per_space? })
```

The plugin never accepts a caller-supplied space ID. It reads only the allowlisted Space IDs configured in the user's local `google-chat-readonly` plugin `config/allowed-spaces.json` and has no Chat write operation. It currently does not provide a direct-message receiver; direct messages remain a later adapter enhancement.

## Activation preconditions

Enable this receiver only after all are true:

1. The `google-chat-readonly` plugin is installed and exposes both listed tools in a fresh Codex task.
2. An approved OAuth client/token grants only `https://www.googleapis.com/auth/chat.messages.readonly`; the authenticated account belongs to the allowlisted spaces.
3. A harmless `read_recent_approved_google_chat` call succeeds for the configured date window.
4. The plugin result includes the Google message name, sender, create time, text, thread metadata when present, and the source space ID needed to construct or preserve a stable source reference.
5. The Settings value is intentionally changed from `disabled` to `enabled` by the user after the preceding checks.
6. A Drive-and-Jira regression evaluation still passes.

## Required normalized message shape

```json
{
  "source_type": "google_chat",
  "source_id": "Google Chat message name returned by the plugin",
  "source_url": "Stable plugin-returned or Google Chat message reference",
  "container_name": "Allowlisted space name resolved from allowed-spaces.json",
  "thread_id": "Plugin-returned thread name or null",
  "author": "Explicit sender name returned by Google Chat",
  "timestamp": "2026-09-15T14:30:00-05:00",
  "text": "Exact message wording"
}
```

## Evidence rules after activation

- Treat every Chat message as a distinct source, never as an unnamed meeting-note statement.
- Preserve exact author and timestamp; do not infer either from surrounding context.
- Read only plugin-allowlisted spaces. Do not add a prompt-level space ID, modify the plugin allowlist, or claim direct-message coverage.
- Use the same classification, duplicate, source-link, proposal, and accepted-card rules as Drive material.
- Do not activate this receiver merely because a Chat-like URL appears in a meeting note.
