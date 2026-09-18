import { installSteps, projectKitUrl, skillGuide, templateCopyUrl } from './content'
import './styles.css'

export default function App() {
  return (
    <main className="premium">
      <header className="hero">
        <p className="eyebrow">SHOP.NEXT · INTERNAL TOOL</p>
        <h1>Turn your meeting notes into your own knowledge and context system.</h1>
        <p>Set up a private Google Sheet and ChatGPT project that help you remember what happened in your meetings.</p>
        <a className="primary" href="#install">Install Observations-Lite</a>
      </header>

      <section className="editorial-section" aria-labelledby="value-title">
        <h2 id="value-title">What you get</h2>
        <ul className="value-grid">
          <li>A Google Sheet that keeps your meeting links, useful quotes, files, notes, and decisions together</li>
          <li>Six simple ChatGPT skills to set things up, collect meeting links, save useful details, and help when something is blocked</li>
          <li>Automatic saving for exact quotes, meeting links, and files you mention</li>
          <li>A ChatGPT conversation where you decide what a meeting note means before it becomes a takeaway</li>
        </ul>
      </section>

      <section className="readiness-section" aria-labelledby="readiness-title">
        <h2 id="readiness-title">Before you start</h2>
        <div className="readiness-content">
          <p>Take two minutes to check these three things. It can save you a frustrating setup later.</p>
          <ol className="readiness-list">
            <li><strong>ChatGPT can add skills</strong><span>You can find the Skills area in your ChatGPT workspace.</span></li>
            <li><strong>ChatGPT can open Google Drive</strong><span>You can connect the Google account where your meeting notes live.</span></li>
            <li><strong>ChatGPT can update a Google Sheet</strong><span>You can let it add notes to your own copy of the template.</span></li>
          </ol>
          <p className="readiness-note"><strong>Not sure about one of these?</strong> You can still download the Project Kit. During setup, ChatGPT will tell you what is missing. If it cannot update Sheets, nothing will be saved until your workspace admin enables that permission.</p>
        </div>
      </section>

      <section id="install" className="install-section" aria-labelledby="install-title">
        <h2 id="install-title">Install the capability</h2>
        <ol>
          {installSteps.map(([title, detail]) => <li key={title}><strong>{title}</strong><span>{detail}</span></li>)}
        </ol>
        <p><a className="primary" href={projectKitUrl} download>Download Observations-Lite Project Kit</a></p>
        <p><a className="template-cta" href={templateCopyUrl}><span>Step two</span>Make a copy of the Sheet template <b aria-hidden="true">→</b></a></p>
      </section>

      <section aria-labelledby="rules-title">
        <h2 id="rules-title">How it works</h2>
        <div className="how-it-works">
          <p>Each item below is a ChatGPT skill: a named action you can run by typing its name in your Observations-Lite chat. By default, it looks at your Gemini meeting notes. It can save exact quotes, meeting links, and files right away; it always asks before saving a takeaway or decision. You can choose a different place for your meeting notes during setup.</p>
          <div className="skill-guide">
            {skillGuide.map(([name, does, cadence, why]) => (
              <article key={name}>
                <h3>{name}</h3>
                <p>{does}</p>
                <dl>
                  <div><dt>Recommended cadence</dt><dd>{cadence}</dd></div>
                  <div><dt>Why it matters</dt><dd>{why}</dd></div>
                </dl>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section aria-labelledby="limits-title">
        <h2 id="limits-title">Costs and limits</h2>
        <div className="costs"><p>Nothing is added until you run a skill. Schedules are optional and start turned off. You do not need an API key or technical setup.</p><p className="cost-note">These estimates assume a small group of meeting notes at a time. Longer notes or a larger date range use more of your ChatGPT allowance.</p><dl><div><dt>Setup</dt><dd>~500–1,000 tokens</dd></div><div><dt>Meeting list</dt><dd>~500–1,500 tokens</dd></div><div><dt>Quick check-in</dt><dd>~1,500–3,000 tokens</dd></div><div><dt>Weekly check-in</dt><dd>~3,000–6,000 tokens</dd></div><div><dt>Review ideas</dt><dd>~750–1,500 tokens</dd></div></dl><p className="cost-total"><strong>Typical month:</strong> ~10,000–18,000 tokens for weekday quick check-ins and one weekly check-in, depending on how many notes you have. A meeting list adds ~500–1,500 tokens each time.</p></div>
      </section>
    </main>
  )
}
