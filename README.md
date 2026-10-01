# Observations-Lite

An internal Google Sheets and ChatGPT workflow for turning meeting notes into a personal knowledge and context system.

Observations-Lite is designed for people who work primarily in Google Workspace and ChatGPT. It keeps the durable workspace in a private Google Sheet, makes source and behavior choices editable in one Settings tab, and keeps interpretation under human review.

## What it does

- Captures only novel, traceable quotes, activities, and artifacts automatically.
- Preserves source links and verbatim quote wording in `Cards`.
- Sends assumptions, learnings, insights, decisions, outcome interpretations, and interpretive connections to `Review` for approval.
- Lets each user choose Gemini Notes (recommended), a Drive folder, or specific Docs as a source.
- Uses no API key, model backend, or Codex installation. An optional, user-owned Apps Script imports Gemini note metadata only; optional weekday and weekly ChatGPT schedules are created only when a user asks.

## User installation

1. Download the **Observations-Lite Project Kit** from the GitLab Pages site.
2. In ChatGPT, upload and install the five included skill ZIPs from **Plugins → Skills**.
3. Create an **Observations-Lite** Work project and add `project/PROJECT-SETUP.md` from the kit.
4. Connect Google Drive with an account that can update your copied Sheet.
5. Make a private copy of the Sheet template and run `@setup-observations-lite`. If you chose Gemini Notes, optionally install the one-time importer in `apps-script/gemini-meeting-importer/` before running `@run-lite-review` or `@run-weekly-pulse`.
6. Optionally ask Work to create a weekday Lite Review or weekly Pulse schedule after the first successful manual run.

The private Sheet copy is a separate, deliberate step: it gives the user ownership in the correct Google account. The Project Kit does not create a Sheet in someone’s Drive automatically.

## How it works

```text
Chosen meeting notes
        ↓
ChatGPT Work skill (reads Settings first)
        ↓
Cards: traceable evidence only
        ↓
Review: interpretation awaiting user decision
```

Settings is the authority on every run. Users can change the source mode, source scope, review window, team context, auto-capture behavior, and approval boundary without editing prompts or code.

Lite Review and Weekly Pulse show newly created interpretations under **Proposals to review now** in the same chat response. `@review-observations-proposals` is optional: use it later to work through an existing Review backlog.

## Evidence rules

| Automatically capture | Send for approval |
| --- | --- |
| Traceable quotes | Assumptions |
| Activities | Learnings and insights |
| Artifacts | Decisions |
| Source links | Outcome interpretations and interpretive connections |

## Package map

- `src/`: GitLab Pages installer experience.
- `skills/`: five portable ChatGPT skill definitions and their installation guide.
- `apps-script/gemini-meeting-importer/`: an optional one-time Sheets importer for Gemini note metadata.
- `project/`: instructions to add to an Observations-Lite ChatGPT Work project.
- `scripts/`: deterministic Project Kit archive generator.
- `prompts/`: legacy prompt artifacts retained as technical reference, not the primary installation path.
- `template/`: clean-template provenance and schema guidance.
- `docs/`: technical reference and troubleshooting detail.

## Maintainer setup

Requirements: Node.js 22 or later and access to this internal GitLab project.

```sh
npm install
npm run test
npm run typecheck
npm run lint
npm run build
```

The build is static and uses the Pages domain root as its deployment base path. It generates `public/downloads/observations-lite-project-kit.zip` before building, and GitLab Pages configuration lives in `.gitlab-ci.yml`.

## Boundaries and support

The package never stores or verifies Google Drive credentials. ChatGPT access to Drive depends on the user's plan and workspace permissions. If a file is unavailable, use `@troubleshoot-observations-access`; it guides the user to reconnect Drive, choose the intended Google account, request sharing access, or select a Doc manually.

For product changes, preserve the evidence boundary: raw traceable evidence may be captured automatically, while interpretation remains review-gated.
