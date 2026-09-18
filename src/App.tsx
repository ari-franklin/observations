import { installSteps, projectKitUrl, templateCopyUrl } from './content'
import './styles.css'

export default function App() {
  return (
    <main className="premium">
      <header className="hero">
        <p className="eyebrow">SHOP.NEXT · INTERNAL TOOL</p>
        <h1>Turn your meeting notes into your own knowledge and context system.</h1>
        <p>Install a ChatGPT Work project that turns selected meeting notes into traceable evidence in your private Google Sheet.</p>
        <a className="primary" href="#install">Install Observations-Lite</a>
      </header>

      <section className="editorial-section" aria-labelledby="value-title">
        <h2 id="value-title">What you get</h2>
        <ul className="value-grid">
          <li>A Google Sheet template for traceable activities, quotes, and artifacts, with assumptions, insights, and decisions held for review</li>
          <li>Five ChatGPT skills for setup, evidence capture, review, and access support</li>
          <li>Automatic capture for traceable quotes, activities, and artifacts</li>
          <li>A direct ChatGPT conversation for reviewing interpretations and decisions</li>
        </ul>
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
        <p>By default, Gemini meeting notes flow through a ChatGPT review. Quotes, activities, and artifacts may be added automatically; interpretations wait in Review for your decision. You can choose another meeting source in Settings.</p>
      </section>

      <section aria-labelledby="limits-title">
        <h2 id="limits-title">Costs and limits</h2>
        <div className="costs"><p>Evidence is captured only when you run a review skill. Optional schedules are off by default. No API key, script, or infrastructure setup is required.</p><p className="cost-note">Planning estimates assume a small set of meeting notes and a bounded review window. Longer transcripts or wider source scopes use more of your ChatGPT allowance.</p><dl><div><dt>Setup</dt><dd>~500–1,000 tokens</dd></div><div><dt>Lite Review</dt><dd>~1,500–3,000 tokens</dd></div><div><dt>Weekly Pulse</dt><dd>~3,000–6,000 tokens</dd></div><div><dt>Proposal Review</dt><dd>~750–1,500 tokens</dd></div></dl><p className="cost-total"><strong>Typical month:</strong> ~10,000–18,000 tokens for weekday Lite Reviews plus one Weekly Pulse, depending on note volume.</p></div>
      </section>
    </main>
  )
}
