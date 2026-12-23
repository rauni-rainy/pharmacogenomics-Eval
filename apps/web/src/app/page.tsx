"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { catalog, request, message, type Catalog } from "@/lib/api";

function Topics() {
  const [data, setData] = useState<Catalog | null>(null);
  const [error, fail] = useState("");
  useEffect(() => {
    const ctrl = new AbortController();
    request("panel/catalog", catalog, {signal:AbortSignal.any([ctrl.signal,AbortSignal.timeout(12000)])})
      .then(d => { if (!ctrl.signal.aborted) setData(d); })
      .catch(e => { if (!ctrl.signal.aborted) fail(message(e)); });
    return () => ctrl.abort();
  }, []);
  return <section className="preview">
    <div className="spread"><span className="eyebrow">Explore by medication</span><span className="code">GRCh38</span></div>
    {error ? <p role="alert">Catalog unavailable. {error}</p> : !data && <p role="status">Loading evidence…</p>}
    {data?.topics.map(t => <Link className="topicline" key={t.drug} href={"/panel?drug=" + encodeURIComponent(t.drug)}>
      <span>{t.drug}<small>{t.category}</small></span><span className="code">{t.genes.join(" + ")} ↗</span>
    </Link>)}
    {data && <p className="small">Source-linked research · {data.release}</p>}
  </section>;
}

export default function LandingPage() {
  return <main className="wrap">
    <div className="hero">
      <div>
        <p className="eyebrow">Pharmacogenomics &nbsp; / &nbsp; South Asia</p>
        <h1>What does your<br/><em>panel miss?</em></h1>
        <p className="intro">Compare a genetic test’s marker list with published drug research. Explore South Asian allele frequencies and see where a sample leaves questions unanswered.</p>
        <div className="actions">
          <Link className="primary" href="/panel">Review a panel &nbsp; →</Link>
          <Link className="secondary" href="/upload">Try a synthetic sample</Link>
        </div>
        <p className="small">Use public marker IDs or synthetic examples. Keep personal data private.</p>
      </div>
      <Topics/>
    </div>
    <section className="explain">
      <article><span className="eyebrow">01 / Study design</span><h2>Check the assay</h2><p>Which sites from Indian tuberculosis research are in a panel? Start with isoniazid and compare NAT2 markers.</p></article>
      <article><span className="eyebrow">02 / Missing evidence</span><h2>Test the sample</h2><p>Compare complete and incomplete examples. A marker can be on the assay even if the file lacks an acceptable call.</p><Link className="textlink" href="/report/missing">Inspect a missing site →</Link></article>
      <article><span className="eyebrow">03 / Population context</span><h2>Trace the numbers</h2><p>Recalculate allele frequencies from study counts and follow the source links. Group frequencies never change a sample’s result.</p></article>
    </section>
  </main>;
}
