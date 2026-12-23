import Link from "next/link";

export default function LandingPage() {
  return <main className="wrap">
    <div className="hero">
      <div>
        <p className="eyebrow">Pharmacogenomics &nbsp; / &nbsp; South Asia</p>
        <h1>One missing site.<br/><em>A different answer.</em></h1>
        <p className="intro">Explore a synthetic genetic panel. Remove one observation to see why a result gets withheld, then compare published allele frequencies across three cohorts.</p>
        <div className="actions">
          <Link className="primary" href="/report/complete">Explore the panel &nbsp; →</Link>
          <Link className="secondary" href="/upload">Choose a sample</Link>
        </div>
        <p className="small">No account, API key or personal genome required.</p>
      </div>
      <section className="preview">
        <div className="spread"><span className="eyebrow">Synthetic example</span><span className="code">GRCh38</span></div>
        <h2>CYP2C19</h2>
        <p className="muted">Three required observations</p>
        <div className="markers">
          {["rs12248560","rs4986893","rs4244285"].map((rs,i) =>
            <div key={rs} className={i===1?"lost":""}><span>{rs}</span>
              <b>{["C/C", "—", "G/A"][i]}</b><small>{i===1?"Missing":"Observed"}</small>
            </div>
          )}
        </div>
        <h3 className="amber">Pattern withheld</h3>
        <p>Without the middle site the panel cannot distinguish all supported patterns.</p>
        <Link className="textlink" href="/report/missing">Inspect the missing evidence →</Link>
      </section>
    </div>
    <section className="explain">
      <article><span className="eyebrow">01 / Observations</span><h2>18 sites</h2><p>See reference alleles, observed bases and missing calls across seven genes.</p></article>
      <article><span className="eyebrow">02 / Interpretation</span><h2>2 limited models</h2><p>Inspect CYP2C19 and CYP2C9 example patterns. Five other genes show coverage only.</p></article>
      <article><span className="eyebrow">03 / Context</span><h2>3 cohorts</h2><p>Compare South Asian, East Asian and non-Finnish European study frequencies independently of each sample.</p></article>
    </section>
  </main>;
}
