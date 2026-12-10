# Weekly Prep Briefing Contract

## Workflow boundary

| Workflow | Cadence | Orientation | Roadmap movement proposals |
| --- | --- | --- | --- |
| Weekly Prep | Pre-IPM (e.g., Thursday 9:30 a.m. CT) or manual | Prospective planning | Yes, advisory for discussion only |
| Weekly Observations | Friday | Retrospective synthesis | No |
| Stakeholder Drumbeat | Weekly share-out | Verified progress narrative | No; report approved/current state only |

## Roadmap semantics

```text
Strategic pillar
  └── Later: durable workstream or opportunity bundle (may have no end date)
        └── Subtask: candidate piece of work
              └── Next: shaped near-term roadmap card (curated)
                    └── Now: active focus (ordinarily 3–5 priorities)
                          └── Done/archive: completed and released
```

- Ordinarily recommend **3–5 active `Now` priorities**. Never pad to 3 or silently add a 6th. Exceed the WIP limit only with an explicit exceptional rationale.
- `Done/archive` requires verified completion and release, not deprioritization. Preserve mixed state when a linked epic has incomplete children.
- `Hold` is a successful planning result whenever placement remains appropriate, evidence is insufficient, capacity is constrained, or a dependency is unresolved.

## Reasoning triggers

- **Decompose (`decompose-it`):** Invoke only when a candidate mixes goals, couples multiple workstreams, or needs a decision-ready next-week slice. Preserve durable `Later` containers.
- **Prioritize (`prioritize-it`):** Always run. Prioritize outcomes before initiatives/bets. Return `ranked`, `conditional`, or `evidence-gapped`.
- **Validate (`validate-it`):** Invoke only when a leading recommendation depends on conflicting evidence, weak causal logic, an unclear success signal, or a consequential assumption (`yellow` → conditional; `red`/`blocked` → pre-IPM decision or evidence question).
- **Explain (`explain-it`):** Always run last for audience `self` preparing for team pre-IPM (tactical horizon). When no validation conflict applies, execute prioritization + explanation in a single pass. Keep titles plain-English and ≤ 12 words.

## Movement proposal fields

For each proposed movement (`Later → Next`, `Next → Now`, `Now → Done/archive`, `Hold`), include:
- **Card or candidate**
- **Current state → Proposed state**
- **Why it matters / Why now**
- **Evidence** (explicit Card IDs, Jira keys, or source links)
- **Confidence** (`High` / `Medium` / `Low` + short reason)
- **Dependencies or capacity tradeoff**
- **What would change the view**

Omit empty movement subsections or state `None supported this week`.

## Decision-first briefing layout

Use this exact top-to-bottom hierarchy so planning decisions never compete with diagnostics:

1. **Header:** `Weekly Prep — YYYY-MM-DD: [plain-English priority call]` + team name & run window.
2. **Source-status callout:** Compact freshness line for Roadmap, Jira, Observations, and Outcome/KCPI dashboard.
3. **Pre-IPM decisions and evidence questions** *(top, expanded, easy to scan)*
4. **Recommended active priorities** *(3–5 active `Now` priorities + conditional next pull)*
5. **Proposed roadmap movements** *(`Later → Next`, `Next → Now`, `Now → Done/archive`, `Hold`)*
6. **Dependencies, risks, and sequencing**
7. **Supporting diagnostics** *(compact/collapsible)*:
   - Bottom line and prioritization result type (`ranked` / `conditional` / `evidence-gapped`)
   - Captured source snapshots
   - Source freshness and limitations
   - Material capacity pressure (only when routine/incident work materially constrains active roadmap work)
   - Drumbeat / stakeholder watch items (planning notes only)
   - Evidence, confidence, assumptions, contradictions, and what would change the view
8. **Source roster and next-comparison baseline** *(roadmap snapshot/commit, Jira window & linked keys, accepted Card IDs, outcome dashboard window)* + schema-validated `run-receipt`.
