# Observations

Observations helps you turn meeting notes and other work updates into a reviewable record of what happened. It keeps source-backed evidence in your own Google Sheet and presents interpretations for your approval. You can run it with an agent when you need it, or arrange a schedule once the manual workflow works.

## How it works

1. Choose the sources you want to review, such as Gemini meeting notes in Google Drive, local Zoom text transcripts, or read-only Jira activity.
2. Observations reads your settings, looks for new material, and checks for duplicates.
3. It records traceable facts, artifacts, and attributed quotes as Cards. Each Card should point back to its source.
4. It proposes interpretations, insights, decisions, and connections for you to review. Those are written only when you approve them.
5. A daily review captures recent evidence; a weekly review brings accepted evidence together. An on-demand review can focus on one note or local text file.

Your Sheet and source permissions remain under your control. A schedule does not collect anything until a run actually takes place. Jira access is read-only. Review outputs and source links before relying on them; the tool cannot replace your judgment.

## What you need

- An agent environment that can use the included skills, such as Codex or another compatible coding agent. Python 3 and Git are needed for the local installer and scripts.
- A Google account, a private Google Drive folder and a Google Sheet accessible to your agent. The agent needs suitable Drive and Sheets connections or credentials for the operations you ask it to perform.
- Optional: access to your chosen Jira projects, local Zoom text transcripts, and an LLM provider for workflows that use one. Configure only the sources and providers you intend to use.

## Set up locally

1. Clone this repository, then install the skills and scripts into the project where you want to use them:

   ```sh
   git clone https://github.com/ari-franklin/Observations.git
   cd Observations
   ./install-observations.sh /path/to/your/project
   ```

   To upgrade an existing installation, add `--upgrade`. The installer preserves an existing Pulse routing configuration and does not modify your Sheet.

2. Open the target project in your agent and ask: **“Set up Observations.”** The [onboarding walkthrough](.agents/contracts/observations/onboarding-walkthrough.md) guides the agent through your preferences, sources, time zone, and Sheet settings. Start with manual runs; schedules are optional.
3. Create or select your own private Drive folder and Sheet. The downloadable ChatGPT bundle contains starter CSVs for Settings and Cards. Consult the [Sheet contract](.agents/contracts/observations/sheet-contract.md) for the full structure and review the remaining tabs and fields your chosen workflows require.
4. Enable only the sources you want, confirm that the agent can read them and update your Sheet, and run a small daily review. Inspect the resulting Cards and approve only the proposed interpretations you want to keep.

For a ChatGPT project, build or download `observations-chatgpt-work-bundle.zip`, follow its Quick Start, and connect your own Drive account. Local transcript access depends on the host environment and is not available in every ChatGPT setup.

## Everyday use

- “Run daily Observations for today.”
- “Run weekly Observations.”
- “Review this meeting note with on-demand Observations.” Supply a Google Doc link or a local UTF-8 text file that your environment can read.
- Review the numbered proposals and explicitly approve the ones you want recorded.

The daily, weekly, and on-demand skills are in [`.agents/skills`](.agents/skills); the contracts explain the evidence and review rules. [`.agents/scripts`](.agents/scripts) contains the local helpers. [`observations-site`](observations-site) contains the companion site and a script to rebuild the downloadable bundles.

## Develop and verify

```sh
python3 -m unittest discover -s tests
python3 .agents/scripts/obs_validate.py contracts
python3 observations-site/scripts/build-bundles.py
```

These checks exercise local behavior and contracts. They do not verify your Google, Jira, or model-provider connections; test those separately with your own settings. The companion site has its own `package.json` for local development and builds.
