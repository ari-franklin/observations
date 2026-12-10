import { InstallHub } from './InstallHub';

const inPractice = [
  [
    '01',
    'Run a weekly review (automatic or on demand):',
    'Summarizes the week’s meetings, verbatim speaker-attributed quotes, artifacts, and scoped Jira activity.',
  ],
  [
    '02',
    'Review the findings and choose what to save:',
    'Read a concise recap, then approve only the decisions, learnings, insights, or tasks you want added to your private Google Sheet.',
  ],
  [
    '03',
    'Trigger a daily or single-meeting review anytime:',
    'Need to capture yesterday’s sync right away? Run a manual review on demand without waiting for the weekly cadence.',
  ],
  [
    '04',
    'Build a reusable memory over time:',
    'Every approved card lives in your own Observations Cards Google Sheet, making it easy to spot recurring patterns and ground future planning in real evidence.',
  ],
];

const workflow = [
  [
    '01',
    'Collect only what changed',
    'Preflights today’s Gemini meeting notes, optional local Zoom transcripts, and scoped read-only Jira updates—short-circuiting quiet days at near-zero token cost.',
  ],
  [
    '02',
    'Keep evidence honest',
    'Separates facts, verbatim speaker-attributed quotes, signals, and interpretations. A recap or paraphrase never becomes a quote.',
  ],
  [
    '03',
    'Deduplicate without bloat',
    'Checks against your entire Observations Cards Sheet using compact range reads or local BM25 Top-K—cutting historical ledger context by over 96%.',
  ],
  [
    '04',
    'Let people decide',
    'Auto-saves only novel, traceable activities, artifacts, and verbatim excerpts. Assumptions, learnings, insights, decisions, and tasks stay numbered proposals until you approve them.',
  ],
];

const boundaries = [
  ['Google Drive', 'Gemini meeting notes whose titles end in “Notes by Gemini.” Reads Summary & Notes first, pulling transcript slices only when needed.'],
  ['Google Sheets', 'Your private “Observations Cards” Sheet is the single system of record—no external database, API key, or Apps Script required.'],
  ['Local Zoom (Optional)', 'Read-only local .txt transcripts with SHA-256 attribution and automatic correlation against Gemini notes so one meeting never counts twice.'],
  ['Jira (Optional, Read-Only)', 'Scoped daily activity for your configured project keys. Observations never creates or mutates Jira tickets.'],
  ['NotebookLM (Weekly)', 'Optional Friday executive briefing & track-specific Studio decks grounded in accepted Cards and high-signal raw notes.'],
];

const onboardingSteps = [
  [
    'A',
    'Manual or Automatic?',
    'Choose on-demand runs ("Run daily Observations") or opt in to a recurring weekday 5:00 PM daily + Friday 9:00 AM weekly schedule (ChatGPT Work Scheduled Tasks or Antigravity /schedule). Approval gates still apply either way.',
  ],
  [
    'B',
    'Which Jira board(s)?',
    'Pick your your Jira project keys (e.g., PROJ, TEAM, or your own board) or reply "none" to skip Jira. Access is strictly read-only—Observations never creates or edits tickets.',
  ],
  [
    'C',
    'Google Drive & Sheet',
    'Connect Drive, import the data-free Observations Cards template, confirm your "Notes by Gemini" suffix and timezone, and save your Sheet/folder IDs in Settings.',
  ],
  [
    'D',
    'Local Zoom & Teams (Optional)',
    'Antigravity/CLI users can point to their local Zoom transcripts folder; everyone can optionally add 1–3 team names or bets so Top-K matching feels tailored from day one.',
  ],
];

const proofPoints = [
  ['<=10K', 'Monthly token cap per user (0 tokens on quiet weeks)'],
  ['96%+', 'Smaller ledger context vs. reading full Cards'],
  ['0', 'Databases or paid add-ons required (stdlib Python 3.12+)'],
];

export default function Home() {
  return (
    <main>
      <nav className="nav shell" aria-label="Primary navigation">
        <a className="brand" href="#top" aria-label="Observations home">
          <span className="brand-mark">O</span>Observations
        </a>
        <div className="nav-links">
          <a href="#how-it-works">How it works</a>
          <a href="#sources">Sources</a>
          <a href="#onboarding">Onboarding</a>
          <a href="#upgrade">Upgrade</a>
          <a className="nav-cta" href="#install">
            Install
          </a>
        </div>
      </nav>

      <section className="hero shell" id="top">
        <div className="eyebrow">
          <span /> Observations · Direct API &amp; Token-Optimized v4.4
        </div>
        <h1>
          Work moves fast.
          <br />
          <em>Keep the meaning.</em>
        </h1>
        <p className="hero-copy">
          Observations turns your meetings and delivery updates into a calm, traceable review queue in your own Google
          Sheet—with full quality, human approval, and a ~10,000 tokens/month cap per user.
        </p>
        <div className="hero-actions">
          <a className="button button-primary" href="#install">
            Install Observations <span>↓</span>
          </a>
          <a className="text-link" href="#upgrade">
            Already installed? Upgrade to v4.4 <span>→</span>
          </a>
          <a className="text-link" href="#how-it-works">
            See how it works <span>↓</span>
          </a>
        </div>
        <div className="hero-note">
          <span className="note-dot" /> Built for review, not automatic conclusions. Evidence is captured only when you run a review.
        </div>
      </section>

      <section className="signal-strip">
        <div className="shell strip-grid">
          {proofPoints.map(([stat, label]) => (
            <p key={stat}>
              <strong>{stat}</strong> — {label}
            </p>
          ))}
        </div>
      </section>

      <section className="section shell" id="how-it-works">
        <div className="section-heading">
          <p className="kicker">The daily &amp; weekly rhythm</p>
          <h2>From a noisy week to a review worth having.</h2>
        </div>
        <div className="practice-box">
          <p className="practice-label">What it looks like in practice</p>
          <ul className="practice-list">
            {inPractice.map(([num, lead, copy]) => (
              <li key={num}>
                <span className="practice-num">{num}</span>
                <span>
                  <strong>{lead}</strong> {copy}
                </span>
              </li>
            ))}
          </ul>
        </div>
        <div className="workflow-grid">
          {workflow.map(([number, title, copy]) => (
            <article className="workflow-card" key={number}>
              <span className="step-number">{number}</span>
              <h3>{title}</h3>
              <p>{copy}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="section dark-section" id="sources">
        <div className="shell source-layout">
          <div>
            <p className="kicker kicker-light">Private by default</p>
            <h2>
              Enough context to be useful.
              <br />
              Not so much that it becomes noise.
            </h2>
            <p className="source-intro">
              Everything lives in your own your Google Drive and Google Sheet. Turn sources on or off anytime
              in the <code>Settings</code> tab without reinstalling.
            </p>
          </div>
          <div className="source-list">
            {boundaries.map(([name, description], index) => (
              <article className="source-item" key={name}>
                <span>{String(index + 1).padStart(2, '0')}</span>
                <div>
                  <h3>{name}</h3>
                  <p>{description}</p>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="section shell approval-section">
        <div className="approval-label">The guardrail</div>
        <div>
          <h2>
            It can surface evidence.
            <br />
            It cannot decide what it means for you.
          </h2>
          <p>
            Activities, artifacts, and verbatim speaker-attributed excerpts are preserved only when novel and traceable.
            Assumptions, learnings, insights, decisions, and connections always stay numbered proposals until you choose
            which ones to accept.
          </p>
        </div>
      </section>

      <section className="section shell" id="onboarding">
        <div className="section-heading">
          <p className="kicker">Guided setup · ChatGPT Work &amp; Antigravity</p>
          <h2>First-time onboarding, step by step.</h2>
        </div>
        <div className="workflow-grid">
          {onboardingSteps.map(([letter, title, copy]) => (
            <article className="workflow-card" key={letter}>
              <span className="step-number">STEP {letter}</span>
              <h3>{title}</h3>
              <p>{copy}</p>
            </article>
          ))}
        </div>
        <div className="onboarding-prompt">
          <span className="step-number">KICKOFF PROMPT (CHATGPT WORK OR ANTIGRAVITY)</span>
          <code>
            Set up Observations for me — walk me through choosing manual vs. automatic runs, my Jira project keys, my
            Google Sheet, optional Zoom transcripts, and my teams/bets.
          </code>
        </div>
      </section>

      <section className="install shell" id="install">
        <div className="install-copy">
          <p className="kicker">Install Observations</p>
          <h2>Set it up once in five minutes.</h2>
          <p>
            Pick <strong>ChatGPT Work</strong> if you want a zero-code setup in your browser, or{' '}
            <strong>Antigravity / Codex / CLI</strong> if you work locally and want local Zoom transcript slicing and
            deterministic BM25 scripts.
          </p>
        </div>
        <InstallHub />
      </section>

      <footer className="footer shell">
        <a className="brand" href="#top">
          <span className="brand-mark">O</span>Observations
        </a>
        <p>Observations · A calmer daily &amp; weekly practice for preserving signal in real work.</p>
      </footer>
    </main>
  );
}
