'use client';

import { useEffect, useState } from 'react';

type InstallMode = 'chatgpt' | 'local' | 'upgrade';

const LOCAL_INSTALL_CMD = 'bash install-observations.sh';
const UPGRADE_CMD = 'bash install-observations.sh --upgrade';

export function InstallHub() {
  const [mode, setMode] = useState<InstallMode>('chatgpt');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  useEffect(() => {
    const syncFromHash = () => {
      if (window.location.hash === '#upgrade') {
        setMode('upgrade');
      }
    };
    syncFromHash();
    window.addEventListener('hashchange', syncFromHash);
    return () => window.removeEventListener('hashchange', syncFromHash);
  }, []);

  const copyCommand = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 2000);
    } catch {
      setCopiedKey(null);
    }
  };

  return (
    <div className="install-panel" id="upgrade">
      <div className="mode-tabs" role="tablist" aria-label="Choose your installation or upgrade path">
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'chatgpt'}
          className={`mode-tab ${mode === 'chatgpt' ? 'is-active' : ''}`}
          onClick={() => setMode('chatgpt')}
        >
          ChatGPT Work
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'local'}
          className={`mode-tab ${mode === 'local' ? 'is-active' : ''}`}
          onClick={() => setMode('local')}
        >
          Antigravity / CLI
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'upgrade'}
          className={`mode-tab ${mode === 'upgrade' ? 'is-active' : ''}`}
          onClick={() => setMode('upgrade')}
        >
          Upgrade to v4.4
        </button>
      </div>

      {mode === 'chatgpt' && (
        <div role="tabpanel">
          <div className="status-row">
            <span className="status-pill">Recommended for everyone</span>
            <span>~5 min setup · Zero code</span>
          </div>

          <a
            className="button button-dark"
            href="./downloads/observations-chatgpt-work-bundle.zip"
            download="observations-chatgpt-work-bundle.zip"
          >
            Download ChatGPT Work Bundle (.zip) <span>↓</span>
          </a>

          <ol className="install-steps">
            <li>
              <strong>Unzip &amp; create a Project:</strong> In ChatGPT Work, create a project named{' '}
              <code>Observations</code>, paste <code>PROJECT-INSTRUCTIONS.md</code>, and upload the{' '}
              <code>skills/</code> files.
            </li>
            <li>
              <strong>Connect Google Drive:</strong> Enable the Drive connector in your ChatGPT Work settings.
            </li>
            <li>
              <strong>Import your private Sheet:</strong> Import the two data-free CSV templates into a new{' '}
              <code>Observations Cards</code> Google Sheet.
            </li>
            <li>
              <strong>Run your first review:</strong> Ask{' '}
              <em>&ldquo;Run daily Observations for today.&rdquo;</em> Enable optional weekday/Friday schedules once you like the output.
            </li>
          </ol>

          <p className="fine-print">
            Includes token-optimized compact Sheet reads (<code>A:G,Q:R</code>), verbatim quote guardrails, and human approval gates. Evidence is captured only when a review runs.
          </p>
        </div>
      )}

      {mode === 'local' && (
        <div role="tabpanel">
          <div className="status-row">
            <span className="status-pill">v4.4 · Python 3.12+ stdlib</span>
            <span>Zero pip packages</span>
          </div>

          <div className="download-stack">
            <a
              className="button button-dark"
              href="./downloads/install-observations.sh"
              download="install-observations.sh"
            >
              Download Installer Script (.sh) <span>↓</span>
            </a>
            <a
              className="button button-outline"
              href="./downloads/observations-local-bundle.tar.gz"
              download="observations-local-bundle.tar.gz"
            >
              Download Offline Bundle (.tar.gz) <span>↓</span>
            </a>
          </div>

          <div className="cmd-box">
            <code>{LOCAL_INSTALL_CMD}</code>
            <button type="button" className="copy-btn" onClick={() => copyCommand('install', LOCAL_INSTALL_CMD)}>
              {copiedKey === 'install' ? 'Copied' : 'Copy'}
            </button>
          </div>

          <ol className="install-steps">
            <li>
              <strong>Run in your workspace:</strong> Installs <code>.agents/scripts/obs_*.py</code>, contracts, skills, and <code>.agents/VERSION</code> cleanly.
            </li>
            <li>
              <strong>Automatic 0-token verification:</strong> Runs <code>obs_validate.py contracts</code> to verify all 7 skills and 12 contracts.
            </li>
            <li>
              <strong>Direct REST &amp; 10K/mo cap:</strong> Use <code>obs_run.py weekly</code>, <code>manual</code>, <code>budget</code>, or <code>install-schedule</code> for local runs capped at ~10,000 tokens/month.
            </li>
          </ol>

          <p className="fine-print">
            Works with Antigravity, Codex, and Claude Code. Source repo:{' '}
            <a
              className="inline-link"
              href="https://github.com/ari-franklin/Observations"
              target="_blank"
              rel="noreferrer"
            >
              ari-franklin/Observations
            </a>
            .
          </p>
        </div>
      )}

      {mode === 'upgrade' && (
        <div role="tabpanel">
          <div className="status-row">
            <span className="status-pill">Safe in-place upgrade · v4.4.0</span>
            <span>Sheet &amp; Cards untouched</span>
          </div>

          <div className="upgrade-callout">
            <strong>No data loss:</strong> Upgrading replaces only local scripts/skills or ChatGPT Project files. Your{' '}
            <code>Observations Cards</code> Google Sheet, <code>Settings</code>, and budget history stay untouched.
          </div>

          <div className="download-stack">
            <a
              className="button button-dark"
              href="./downloads/install-observations.sh"
              download="install-observations.sh"
            >
              Download v4.4 Upgrader Script (.sh) <span>↓</span>
            </a>
            <a
              className="button button-outline"
              href="./downloads/observations-chatgpt-work-bundle.zip"
              download="observations-chatgpt-work-bundle.zip"
            >
              Download v4.4 ChatGPT Work Bundle (.zip) <span>↓</span>
            </a>
          </div>

          <div className="cmd-box">
            <code>{UPGRADE_CMD}</code>
            <button type="button" className="copy-btn" onClick={() => copyCommand('upgrade', UPGRADE_CMD)}>
              {copiedKey === 'upgrade' ? 'Copied' : 'Copy'}
            </button>
          </div>

          <ol className="install-steps">
            <li>
              <strong>Antigravity / Codex / CLI:</strong> Download the script above into your workspace and run{' '}
              <code>bash install-observations.sh --upgrade</code>. Check for future releases anytime with{' '}
              <code>python3 .agents/scripts/obs_run.py check-update</code>.
            </li>
            <li>
              <strong>ChatGPT Work:</strong> Unzip the new bundle, replace <code>PROJECT-INSTRUCTIONS.md</code> and the{' '}
              <code>skills/</code> files in your existing Project—skip the CSV Sheet import.
            </li>
          </ol>

          <p className="fine-print">
            Version manifest:{' '}
            <a className="inline-link" href="./version.json" target="_blank" rel="noreferrer">
              version.json
            </a>{' '}
            (v4.4.0).
          </p>
        </div>
      )}
    </div>
  );
}
