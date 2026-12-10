#!/usr/bin/env bash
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
printf '%s\n' "${NEW_VERSION}" > "${TARGET_DIR}/.agents/VERSION"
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
