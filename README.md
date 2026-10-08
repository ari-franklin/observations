# Observations

Observations is a privacy-conscious workflow for turning meeting notes into a personal, reviewable knowledge system. It pairs a private Google Sheet with reusable ChatGPT skills, helping you retain traceable context without treating every inference as fact.

## Why Observations

Meeting notes contain useful evidence—quotes, activities, links, and artifacts—but the meaning of that evidence requires judgment. Observations keeps those two jobs separate:

- Capture source-backed material in a durable `Cards` workspace.
- Send interpretations, decisions, and insights to `Review` for a person to approve.
- Keep scope, source selection, and review behavior in a single Settings tab.

```text
Chosen meeting notes
        ↓
ChatGPT skill reads Settings
        ↓
Cards: traceable evidence
        ↓
Review: interpretations awaiting approval
```

## What’s included

- A static React landing page for explaining and installing the workflow.
- Five portable ChatGPT skills for setup, lightweight review, weekly pulse, proposal review, and access troubleshooting.
- An optional Google Apps Script importer for Gemini meeting-note metadata.
- A project setup guide, reusable prompts, technical documentation, and a deterministic Project Kit generator.

## Evidence boundary

| Captured automatically | Requires review |
| --- | --- |
| Traceable quotes | Assumptions |
| Activities | Learnings and insights |
| Artifacts and source links | Decisions and outcome interpretations |

This boundary is intentional: source material can be collected when it is traceable; an interpretation only becomes durable after human approval.

## Getting started

1. Build the Project Kit with `npm run package-skills`.
2. Install the included skill packages from `skills/` in a ChatGPT workspace that supports skills.
3. Create an **Observations-Lite** ChatGPT project and add [`project/PROJECT-SETUP.md`](project/PROJECT-SETUP.md).
4. Connect Google Drive with the account that owns your private Sheet copy.
5. Copy the Sheet template, then run `@setup-observations-lite`.
6. If using Gemini Notes, optionally install the importer in [`apps-script/gemini-meeting-importer/`](apps-script/gemini-meeting-importer/) before your first review.

Schedules are optional. Start with a manual Lite Review or Weekly Pulse, then add a cadence only when it is useful to you.

## Repository guide

- [`src/`](src/) — landing-page source.
- [`skills/`](skills/) — portable ChatGPT skill definitions and installation guide.
- [`apps-script/gemini-meeting-importer/`](apps-script/gemini-meeting-importer/) — optional one-time importer.
- [`project/`](project/) — ChatGPT project setup instructions.
- [`scripts/`](scripts/) — Project Kit archive generator.
- [`docs/`](docs/) — technical reference.
- [`template/`](template/) — template provenance and schema guidance.
- [`prompts/`](prompts/) — retained prompt artifacts.

## Local development

Requires Node.js 22 or later.

```sh
npm install
npm run dev
```

Before contributing, run the full verification suite:

```sh
npm run test
npm run typecheck
npm run lint
npm run build
```

`npm run build` regenerates `public/downloads/observations-lite-project-kit.zip` and builds the static landing page into `dist/`.

## Privacy and access

Observations does not store or validate Google Drive credentials. Access to Google Drive depends on the account, workspace, and permissions you choose. If a source cannot be read or a Sheet cannot be updated, use `@troubleshoot-observations-access` to diagnose the gap; no durable update should occur until access is available.

## Contributing

Keep the evidence boundary intact: automatically captured content must be traceable to a source, and interpretations must remain review-gated until explicitly approved.
