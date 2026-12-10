#!/usr/bin/env python3
"""Build downloadable public installer artifacts into observations-site/public/downloads/."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import tarfile
import zipfile
from pathlib import Path

SITE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = SITE_ROOT.parent
DOWNLOADS_DIR = SITE_ROOT / "public" / "downloads"
AGENTS_DIR = REPO_ROOT / ".agents"
OBSERVATIONS_VERSION = (AGENTS_DIR / "VERSION").read_text(encoding="utf-8").strip() if (AGENTS_DIR / "VERSION").is_file() else "4.4.0"

CHATGPT_PROJECT_INSTRUCTIONS = """# Observations for your (v4.4 — Dynamic Settings & Per-User Isolation)

You are the user's private **Observations** assistant. You turn meetings, notes, and delivery updates into a calm, traceable knowledge base stored in their own Google Sheet (`Observations Cards`).

## Non-negotiable rules
1. **Settings first:** Always read `Settings!A1:K20` of the user's `Observations Cards` Google Sheet before reading any source or writing any row.
2. **Compact reads (token-efficient):** Never load all 21 columns of historical `Cards` into context at once. Read `Cards!A:G` and `Cards!Q:R` first to find duplicates or matching `Team`/`Bet` rows, and fetch `H:P` only for the top <= 8 matching rows.
3. **Evidence vs. Interpretation:**
   - **Auto-write only** novel, traceable factual `activity`, `artifact`, and verbatim `quote` Cards (`Title == Exact evidence`, attributed only when a transcript explicitly names the speaker).
   - **Never auto-write** `assumption`, `learning`, `insight`, `decision`, `task`, or `Connections`. Present them as numbered proposals and write **only** the numbers the user explicitly approves.
4. **Plain-English phrasing & honesty:** For non-quote Cards, keep `Title` to **≤ 12 words (~85 chars)** in plain everyday English (no parentheticals or semicolon chains) and keep `What changed` / `Why it matters` to one short sentence each—put ticket keys and specifics in `Exact evidence`. Never turn a paraphrase or summary into a quote, and never invent URLs, Card IDs, or Jira updates.
5. **Read-back verification:** After writing any row to `Cards` or `Connections`, read it back and report the exact `OBS-XXXXXX` / `CON-XXXXXX` IDs.
6. **Evidence is captured only when a review runs** (manually or on a user-enabled schedule), never automatically in the background just because the Sheet exists.
7. **Guided first-time onboarding:** When the user says *"Set up Observations"* (or if `Settings!B3` is blank), run `skills/onboarding-walkthrough.md` step-by-step to configure manual vs. automatic cadence, Jira project keys, Drive/Sheet IDs, optional local Zoom (Antigravity/CLI only), and team/bet tags—writing only to `Settings` until confirmed.
"""

ONBOARDING_WALKTHROUGH = """# Guided Onboarding Walkthrough (ChatGPT Work & Antigravity)

Run this interactive setup whenever a user says **"Set up Observations"** or when their `Observations Cards` Sheet has blank `Settings!B3:B6`. Ask one short group of questions at a time—never overwhelm non-technical users.

## Step 1 — Run cadence: Manual or Automatic?
Ask the user:
- **Manual only (default):** Run whenever you ask *"Run daily Observations for today"* or *"Run weekly Observations."*
- **Automatic schedule (opt-in):**
  - **In ChatGPT Work:** After Step 5 succeeds, create a **Scheduled Task** for weekdays at **5:00 PM** (*"Run daily Observations"*) and optionally Fridays at **9:00 AM** (*"Run weekly Observations"*).
  - **In Antigravity:** After Step 5 succeeds, use `/schedule` to enable `0 17 * * 1-5` (weekday 5:00 PM daily) and `0 9 * * 5` (Friday 9:00 AM weekly).
- Reassure them: even on a schedule, **interpretations (assumptions, learnings, insights, decisions, Connections) are never written without your explicit approval**.

## Step 2 — Which Jira board(s) or project keys? (Optional, Read-Only)
Ask:
- *"Which your Jira project keys (for example your team's board key) should Observations watch for daily delivery context? Or reply `none` to skip Jira."*
- Confirm: Observations is **strictly read-only** in Jira and never creates, edits, or comments on tickets.
- Update `Settings!B9` (`jira_project_keys`) and `Settings!E3:G4` (`Enabled = TRUE/FALSE`) accordingly.

## Step 3 — Google Drive & Private `Observations Cards` Sheet
- Confirm their `Observations` Drive folder and `Observations Cards` Google Sheet (creating or importing from the data-free CSV templates if needed).
- Confirm their Gemini meeting-note suffix (`Notes by Gemini`) and timezone (default `America/Chicago`).
- Write `spreadsheet_id`, `spreadsheet_url`, `folder_id`, `folder_url`, and `timezone` into `Settings!B3:B7` and read them back to verify.

## Step 4 — Local Zoom transcripts (Antigravity / CLI only)
- **If in ChatGPT Work:** Skip cleanly (`Local Zoom transcripts` stays `FALSE` in `Settings!G5`).
- **If in Antigravity / Codex / CLI:** Ask if they save local Zoom `.txt` transcripts (e.g., `/Users/<id>/Documents/Zoom`). If yes, verify the folder is readable (not a symlink) and record it in `Settings!B13` and `Settings!E5:G5 = TRUE`.

## Step 5 — Teams, Bets & First Smoke Test
- Ask for 1–3 team names or active focus areas/bets to seed `Settings!I2:K` (optional—can be left blank and added anytime).
- Offer to run a **first daily review for today (or yesterday)** so they can immediately see the changelog format and how numbered approval proposals work.
"""

CHATGPT_QUICK_START = """# Quick Start: Observations in ChatGPT Work (4 Steps, ~5 Minutes)

No terminal, no API keys, and no coding required.

1. **Create a ChatGPT Work Project**
   - Open ChatGPT Work -> **Projects** -> **New Project** -> name it **Observations**.
   - Paste `PROJECT-INSTRUCTIONS.md` into the Project's **Instructions** box.
   - Upload the `skills/` markdown files from this zip into **Project Files**.

2. **Connect Google Drive**
   - Make sure the **Google Drive** connector is enabled in your ChatGPT Work settings.

3. **Create your private `Observations Cards` Google Sheet**
   - Create a new Google Sheet named `Observations Cards` inside a Drive folder named `Observations`.
   - Import `templates/Observations-Cards-Template-Settings.csv` into a tab named `Settings`.
   - Import `templates/Observations-Cards-Template-Cards.csv` into a tab named `Cards`.
   - Add a blank tab named `Connections` with row 1 headers:
     `Connection ID,From Card ID,Relationship,To Card ID,Created date,Notes`
   - Paste your Sheet URL and ID into `Settings!B3:B4` (or ask the Project: *"Help me finish setting up my Observations Sheet"*).

4. **Run your first review**
   - Ask your Observations project: **"Run daily Observations for today."**
   - Review the numbered proposals and reply with the numbers you want to keep.
   - *(Optional)* Once you like the results, enable a weekday 5:00 PM schedule and a Friday 9:00 AM weekly synthesis schedule.
"""

SETTINGS_CSV = """Setting,Value,Notes,,Source type,Source ID or URL,Enabled,,Mapping type,Key,Value
schema_version,2,Do not create another Observations Cards Sheet.,,Google Drive,Notes by Gemini,TRUE,,team,Example Team,Description of this team's scope
spreadsheet_id,,Paste your Sheet ID here.,,Jira,,FALSE,,team,Other,Broader or cross-cutting work
spreadsheet_url,,Paste your Sheet URL here.,,Local Zoom transcripts,,FALSE,,jira,PROJ,Example Team
folder_id,,Paste your Observations Drive folder ID here.,,,,,,keyword,Example Team,Example Team
folder_url,,Paste your Observations Drive folder URL here.,,,,,,,,,
timezone,America/Chicago,Daily source window.,,,,,,,,,
drive_notes_suffix,Notes by Gemini,Exact filename suffix for meeting-note Docs.,,,,,,,,,
jira_project_keys,,Optional comma-separated read-only Jira keys.,,,,,,,,,
google_chat_status,disabled,Do not read Chat until a supported connector is approved.,,,,,,,,,
last_reinforcement_card_id,,Highest accepted Card ID included in a completed reinforcement review.,,,,,,,,,
last_reinforcement_reviewed_at,,Completion timestamp of the last successful reinforcement review.,,,,,,,,,
zoom_local_root,,Optional local Zoom transcript root (local CLI runtimes only).,,,,,,,,,
last_zoom_successful_scan_at,,Completion timestamp of the last fully processed local Zoom scan.,,,,,,,,,
last_drive_notes_scan_at,,Completion timestamp of the last fully processed Gemini notes scan.,,,,,,,,,
last_jira_scan_at,,Completion timestamp of the last fully processed daily Jira scan.,,,,,,,,,
user_name,,Optional preferred display name for proposals and prompts.,,,,,,,,,
"""

CARDS_CSV = (
    "Title,Type,Team,Source date,Source,Bet,Captured date,Exact evidence,"
    "Source / speaker,Confidence,What changed,Why it matters,"
    "What would change the view,Related cards / bets,Source tab,"
    "Discovered date,Card ID,Status,Last reinforced,Last reviewed,Review due\n"
)

INSTALL_SH = """#!/usr/bin/env bash
set -euo pipefail

# Observations Observations Installer & Upgrader (v4.4.0)
# Installs or upgrades .agents/scripts, .agents/contracts, .agents/skills, and .agents/VERSION.
# Never modifies your Google Sheet, existing Cards, Settings, or ~/.observations/budget.json.

UPGRADE_MODE=false
TARGET_DIR=""

for arg in "$@"; do
  case "$arg" in
    --upgrade|-u)
      UPGRADE_MODE=true
      ;;
    *)
      if [ -z "${TARGET_DIR}" ]; then
        TARGET_DIR="$arg"
      fi
      ;;
  esac
done

TARGET_DIR="${TARGET_DIR:-$(pwd)}"
SSH_REPO_URL="${OBSERVATIONS_SSH_URL:-git@github.com:ari-franklin/Observations.git}"
HTTPS_REPO_URL="${OBSERVATIONS_REPO_URL:-https://github.com/ari-franklin/Observations.git}"
BRANCH="${OBSERVATIONS_BRANCH:-main}"
NEW_VERSION="4.4.0"

EXISTING_VERSION=""
if [ -f "${TARGET_DIR}/.agents/VERSION" ]; then
  EXISTING_VERSION="$(tr -d '[:space:]' < "${TARGET_DIR}/.agents/VERSION")"
elif [ -f "${TARGET_DIR}/.agents/scripts/obs_preflight.py" ]; then
  EXISTING_VERSION="3.x"
fi

if [ "${UPGRADE_MODE}" = true ] || [ -n "${EXISTING_VERSION}" ]; then
  echo "Upgrading Observations (${EXISTING_VERSION:-existing} -> v${NEW_VERSION}) in: ${TARGET_DIR}"
  echo "Your Google Sheet, Cards, Settings, and ~/.observations/budget.json will stay untouched."
else
  echo "Installing Observations (v${NEW_VERSION}) into: ${TARGET_DIR}"
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 (3.12+) is required." >&2
  exit 1
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

BUNDLE_FILE=""
if [ -f "${TARGET_DIR}/observations-local-bundle.tar.gz" ]; then
  BUNDLE_FILE="${TARGET_DIR}/observations-local-bundle.tar.gz"
elif [ -f "${HOME}/Downloads/observations-local-bundle.tar.gz" ]; then
  BUNDLE_FILE="${HOME}/Downloads/observations-local-bundle.tar.gz"
fi

if [ -n "${BUNDLE_FILE}" ]; then
  echo "Using local offline bundle: ${BUNDLE_FILE}"
  tar -xzf "${BUNDLE_FILE}" -C "${TMP_DIR}"
elif command -v git >/dev/null 2>&1; then
  echo "Cloning ${SSH_REPO_URL} (${BRANCH}) via SSH..."
  if GIT_TERMINAL_PROMPT=0 git clone --depth 1 --branch "${BRANCH}" "${SSH_REPO_URL}" "${TMP_DIR}/repo" 2>/dev/null; then
    cp -R "${TMP_DIR}/repo/.agents" "${TMP_DIR}/.agents"
  else
    echo "SSH clone unavailable; falling back to HTTPS (${HTTPS_REPO_URL})..."
    if git clone --depth 1 --branch "${BRANCH}" "${HTTPS_REPO_URL}" "${TMP_DIR}/repo"; then
      cp -R "${TMP_DIR}/repo/.agents" "${TMP_DIR}/.agents"
    else
      echo "Error: Git clone failed. Download observations-local-bundle.tar.gz from the Observations microsite into this folder (or ~/Downloads) and re-run." >&2
      exit 1
    fi
  fi
else
  echo "Error: Neither git nor observations-local-bundle.tar.gz was found." >&2
  exit 1
fi

mkdir -p "${TARGET_DIR}/.agents/scripts" "${TARGET_DIR}/.agents/contracts" "${TARGET_DIR}/.agents/skills"
cp -R "${TMP_DIR}/.agents/scripts/." "${TARGET_DIR}/.agents/scripts/"
cp -R "${TMP_DIR}/.agents/contracts/." "${TARGET_DIR}/.agents/contracts/"
cp -R "${TMP_DIR}/.agents/skills/." "${TARGET_DIR}/.agents/skills/"
printf '%s\\n' "${NEW_VERSION}" > "${TARGET_DIR}/.agents/VERSION"
chmod +x "${TARGET_DIR}"/.agents/scripts/obs_*.py

echo "Validating installed skills and contracts (0 LLM tokens)..."
python3 "${TARGET_DIR}/.agents/scripts/obs_validate.py" contracts

echo ""
echo "Observations v${NEW_VERSION} is ready!"
echo "What's new in v4.4:"
echo "  - Dynamic Settings!A1:K50 control (obs_settings.py): timezone, source enablement (Settings!E:G), team/Jira/keyword mappings (Settings!I:K), and clear conflict notices"
echo "  - New-user isolation: safe exact-name Sheet discovery (never silently adopts shared/ambiguous Sheets), empty Pulse template, and provider-scoped API keys"
echo "  - Live zero-token source fetching (obs_sources.py + obs_run.py --fetch-live): pulls Google Drive (Notes by Gemini), Google Sheets, and read-only Jira via your existing Antigravity/CLI sign-in against the shared 10,000-token monthly budget"
echo "  - Retired the standalone 127.0.0.1:8787 local web server in favor of Antigravity and ChatGPT Work"
echo "  - Per-user config isolation: Settings!A1:K20 is the single source of truth (no hardcoded Jira keys, Zoom paths, or names)"
echo "  - Guided first-time onboarding walkthrough included for both local CLI/IDE and ChatGPT Work installs"
echo "  - Unified weekly & daily evidence capture (same pipeline, 7-day vs 1-day window)"
echo "  - Zero-token workstream Pulse doc routing (obs_pulse.py) even when a meeting yields 0 proposals"
echo "  - Direct REST local CLI runner (obs_run.py) capped at ~10,000 tokens/month per user"
echo "  - Future update check: python3 .agents/scripts/obs_run.py check-update"
echo ""
echo "Next step: open Antigravity, Codex, or Claude Code in ${TARGET_DIR} and ask:"
echo '  First time: "Set up Observations"  (guided onboarding for your Sheet, Jira keys, Zoom root, and teams)'
echo '  Daily run:  "Run daily Observations for today"'
echo "Or run the v4 local CLI directly:"
echo "  python3 .agents/scripts/obs_run.py budget"
"""


def build_bundles(downloads_dir: Path, pages_dir: Path | None = None) -> None:
    downloads_dir.mkdir(parents=True, exist_ok=True)
    onboarding_src = AGENTS_DIR / "contracts/observations/onboarding-walkthrough.md"
    onboarding_text = onboarding_src.read_text(encoding="utf-8") if onboarding_src.is_file() else ONBOARDING_WALKTHROUGH

    # 1. ChatGPT Work Project Bundle (.zip)
    zip_path = downloads_dir / "observations-chatgpt-work-bundle.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("PROJECT-INSTRUCTIONS.md", CHATGPT_PROJECT_INSTRUCTIONS)
        zf.writestr("QUICK-START.md", CHATGPT_QUICK_START)
        zf.writestr("skills/onboarding-walkthrough.md", onboarding_text)
        zf.writestr("templates/Observations-Cards-Template-Settings.csv", SETTINGS_CSV)
        zf.writestr("templates/Observations-Cards-Template-Cards.csv", CARDS_CSV)

        skill_exports = {
            "skills/daily-observations.md": AGENTS_DIR / "skills/daily-observations/SKILL.md",
            "skills/weekly-observations.md": AGENTS_DIR / "skills/weekly-observations/SKILL.md",
            "skills/weekly-prep.md": AGENTS_DIR / "skills/weekly-prep/SKILL.md",
            "skills/observations-overview.md": AGENTS_DIR / "skills/observations/SKILL.md",
            "skills/synthesize-evidence.md": AGENTS_DIR / "skills/synthesize-evidence/SKILL.md",
            "contracts/sheet-contract.md": AGENTS_DIR / "contracts/observations/sheet-contract.md",
            "contracts/pulse-routing-contract.md": AGENTS_DIR / "contracts/observations/pulse-routing-contract.md",
            "contracts/pulse-routing.json": AGENTS_DIR / "contracts/observations/pulse-routing.json",
            "contracts/daily-review-template.md": AGENTS_DIR / "contracts/observations/daily-review-template.md",
            "contracts/weekly-synthesis-contract.md": AGENTS_DIR / "contracts/observations/weekly-synthesis-contract.md",
            "contracts/reinforcement-review-contract.md": AGENTS_DIR / "contracts/observations/reinforcement-review-contract.md",
        }
        for arcname, src in skill_exports.items():
            if src.is_file():
                zf.write(src, arcname=arcname)

    # 2. Local CLI / IDE Installer Script
    sh_path = downloads_dir / "install-observations.sh"
    sh_path.write_text(INSTALL_SH, encoding="utf-8")
    os.chmod(sh_path, 0o755)

    # 3. Offline Local Bundle (.tar.gz)
    tar_path = downloads_dir / "observations-local-bundle.tar.gz"
    with tarfile.open(tar_path, "w:gz") as tf:
        version_file = AGENTS_DIR / "VERSION"
        if version_file.is_file():
            tf.add(version_file, arcname=".agents/VERSION", recursive=False)
        for subdir in ("scripts", "contracts", "skills"):
            target = AGENTS_DIR / subdir
            if target.exists():
                for item in sorted(target.rglob("*")):
                    if "__pycache__" in item.parts or item.name == ".DS_Store":
                        continue
                    arcname = str(item.relative_to(REPO_ROOT))
                    tf.add(item, arcname=arcname, recursive=False)

    # 4. Published version manifest for obs_run.py check-update
    version_manifest = {
        "version": OBSERVATIONS_VERSION,
        "released": dt.date.today().isoformat(),
        "highlights": [
            "Dynamic Settings!A1:K50 control (obs_settings.py): honors timezone, Settings!E:G source enablement, Settings!I:K team/Jira/keyword segmentation, and surfaces config conflicts clearly",
            "Strict new-user isolation: safe Sheet discovery (refuses shared-only or ambiguous Sheets), empty shipped Pulse routing template, and provider-scoped API keys in obs_llm.py",
            "Zero-token live source fetching (obs_sources.py + obs_run.py --fetch-live) for Google Drive (Notes by Gemini), Google Sheets, and read-only Jira via your Antigravity/CLI sign-in",
            "Retired the standalone 127.0.0.1:8787 local web server in favor of Antigravity and ChatGPT Work",
            "Per-user config isolation: Settings!A1:K20 is the single source of truth for Jira keys, Zoom root, teams, and display name",
            "Guided first-time onboarding walkthrough included for local CLI/IDE and ChatGPT Work installs",
            "Unified weekly & daily evidence capture (rolling 7-day vs 1-day window)",
            "Zero-token workstream Pulse doc routing and Living Doc merging (obs_pulse.py)",
            "Direct REST local CLI runner (obs_run.py) capped at ~10,000 tokens/user/month",
            "In-place --upgrade installer support and obs_run.py check-update command",
        ],
        "upgrade_command": "bash install-observations.sh --upgrade",
        "upgrade_url": "https://github.com/ari-franklin/Observations",
    }
    version_json_path = downloads_dir.parent / "version.json"
    version_json_path.write_text(json.dumps(version_manifest, indent=2) + "\n", encoding="utf-8")

    if pages_dir is not None:
        pages_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SITE_ROOT / "static" / "index.html", pages_dir / "index.html")
        for asset in ("favicon.svg", "og.png"):
            src_asset = SITE_ROOT / "public" / asset
            if src_asset.is_file():
                shutil.copy2(src_asset, pages_dir / asset)
        print(f"Assembled GitLab Pages site in: {pages_dir}")

    print(f"Built: {zip_path.name} ({zip_path.stat().st_size} bytes)")
    print(f"Built: {sh_path.name} ({sh_path.stat().st_size} bytes)")
    print(f"Built: {tar_path.name} ({tar_path.stat().st_size} bytes)")
    print(f"Built: {version_json_path.name} (v{OBSERVATIONS_VERSION})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pages-dir", default=None, help="Optional GitLab Pages output dir (e.g. public)")
    args = parser.parse_args()
    if args.pages_dir:
        pdir = Path(args.pages_dir).resolve()
        build_bundles(pdir / "downloads", pages_dir=pdir)
    else:
        build_bundles(DOWNLOADS_DIR)
