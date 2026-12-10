# Outcome Agent Package Contract

## Ownership

An outcome package owns one finished outcome. It must declare its audience, trigger expectation, definition of done, permitted sources, permitted writes, approval gates, prohibited actions, reasoning skills, failure behavior, and evaluation bundle.

Codex Scheduled owns cadence, active or paused state, model, reasoning effort, project, execution environment, and destination. A package may describe its expected schedule but must not create or duplicate its own schedule.

## Authority

- Operate only within the package's declared read and write boundaries.
- A shared reasoning skill owns no schedule, durable state, publication, or platform authority.
- Chat history may aid continuity but never substantiates a claim or replaces a governed source.
- Missing access narrows the result; it never authorizes broader discovery or inferred data.

## Run states

Every run ends in exactly one state:

- `complete`: the outcome contract is satisfied and required writes or links are verified.
- `partial`: a useful, safe result exists, but a named source or artifact is missing, stale, or pending.
- `awaiting_approval`: automated work is complete up to an explicit human authority gate.
- `blocked`: no safe, useful result can be produced without user action or an external-state change.

## Idempotency

Use `agent + reporting window` as the logical idempotency key. A same-window rerun updates the canonical artifact when the package has write authority or states what changed when its output is conversational. Never silently create competing artifacts.

## Failure behavior

- Continue with accessible sources and lower confidence when useful work remains.
- Preserve a reviewable draft when a write or generation fails.
- Never claim an artifact exists until its stable link or readback is verified.
- Treat an approval gate as `awaiting_approval`, not failure.
- A failed advisory-signal delivery does not fail the owned outcome.

## Run receipt

Every final response contains a compact receipt conforming to `run-receipt.schema.json`. Human-readable formatting is allowed, but every required field and final state must be present.

## Advisory signals

Signals conform to `agent-signal.schema.json`. They are source-linked attention requests, never evidence. A receiver must read the cited governed source before using the claim. Signals expire and never trigger a write by themselves.

## Evaluation minimum

Every outcome package evaluates a normal run, quiet period, unavailable or stale source, approval boundary, prohibited write, same-window rerun, required receipt, and any package-specific high-risk behavior.
