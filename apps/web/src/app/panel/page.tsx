"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  catalog, message, request, review, samples, type Catalog, type Review, type Samples,
} from "@/lib/api";

const statuses = {
  inventory_only: "Marker list only",
  example_pattern: "Example pattern available",
  coverage_only: "Coverage only",
  unresolved: "Multiple changed sites · pattern withheld",
  incomplete: "Incomplete evidence · pattern withheld",
};

function percent(n: number) {
  return n.toLocaleString("en-US", { style: "percent", maximumFractionDigits: 3 });
}

function Population({ data }: { data: Review }) {
  const [focus, select] = useState("");
  const site = data.sites.find(s => s.rsid === focus)
    ?? data.sites.find(s => s.groups.length && s.comparison)
    ?? data.sites.find(s => s.comparison || s.groups.length) ?? data.sites[0];
  const row = site.comparison;
  return <section className="surface study">
    <p className="eyebrow">02 / Published evidence</p>
    <h2>How common is this allele?</h2>
    <div className="actions compact">
      {data.sites.map(s => <button key={s.rsid} aria-pressed={s.rsid === site.rsid}
        onClick={() => select(s.rsid)}>{s.rsid}</button>)}
    </div>
    <h3>{site.gene} · {site.rsid} · {site.alt} allele</h3>
    <p className="small">GRCh38 {site.position} · {site.ref} → {site.alt} · {site.state.replaceAll("_"," ")}</p>
    {!row && !site.groups.length && <p>This release has no matching frequency row. The frequency is unknown.</p>}
    {row && <>
      {row.cohorts.map(c => <div className="barrow" key={c.id}>
        <span>{c.label}<small>n = {c.cohort_size.toLocaleString("en-US")}</small></span>
        <div className="track"><div style={{width: percentWidth(c.frequency)}} /></div>
        <b className="code">{percent(c.frequency)}</b>
      </div>)}
      <a className="textlink" target="_blank" rel="noreferrer" href={row.source}>{row.label} ↗</a>
      <p className="small">Published values are rounded. A zero may reflect rounding. Cohort sizes are study totals, not allele denominators.</p>
    </>}
    {!!site.groups.length && <details open>
      <summary>Check the South Indian genotype counts</summary>
      <p>Each row describes one study group. We count one {site.alt} per heterozygote and two per {site.alt}{site.alt} genotype, then divide by twice the number of people.</p>
      <div className="scroll"><table>
        <thead><tr><th>Study group</th><th>{site.ref}{site.ref}</th><th>{site.ref}{site.alt}</th><th>{site.alt}{site.alt}</th><th>Copies</th><th>Frequency</th></tr></thead>
        <tbody>{site.groups.map(group => <tr key={group.label}>
          <td>{group.label}<small>n = {group.people}</small></td>
          <td>{group.ref}</td><td>{group.het}</td><td>{group.alt}</td>
          <td>{group.copies}/{group.denominator}</td><td className="teal">{percent(group.frequency)}</td>
        </tr>)}</tbody>
      </table></div>
      <a className="textlink" href={data.group_source} target="_blank" rel="noreferrer">{data.group_citation} ↗</a>
      <p className="small">Group names follow the publication. These small samples are separate from ExAC. They cannot establish an individual’s ancestry, risk or treatment response.</p>
    </details>}
  </section>;
}

function percentWidth(fraction: number) {
  return (fraction * 100) + "%";
}

function exportReview(data: Review) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type:"application/json"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = "prakriti-" + data.drug.toLowerCase() + "-review.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Workspace({ library, controls }: { library: Catalog, controls: Samples }) {
  const params = useSearchParams();
  const requested = params.get("drug");
  const initial = params.get("sample") ?? "";
  const local = initial && !controls.samples.some(s => s.sample_key === initial);
  const [sample, setSample] = useState(initial);
  const [drug, choose] = useState(requested ?? library.topics[0].drug);
  const [inventory, update] = useState<string[] | null>(null);
  const [inputError, warn] = useState("");
  const [response, receive] = useState<{query:string, data?:Review, error?:string} | null>(null);
  const topic = library.topics.find(t => t.drug === drug);
  const body = JSON.stringify({drug, session_id:sample || null, markers:inventory});
  useEffect(() => {
    const abort = new AbortController();
    request("panel/review", review, {
      method:"POST", headers:{"Content-Type":"application/json"}, body,
      signal:AbortSignal.any([abort.signal,AbortSignal.timeout(12000)]),
    }).then(data => {
      if (abort.signal.aborted) return;
      if (data.digest !== library.digest || data.drug !== drug) throw Error("Evidence changed. Reload the catalog.");
      receive({query:body, data});
    }).catch(e => { if (!abort.signal.aborted) receive({query:body,error:message(e)}); });
    return () => abort.abort();
  }, [body, library.digest, drug]);

  const state = response?.query === body ? response : null;
  const result = state?.data;
  const available = inventory ?? topic?.markers ?? [];
  const change = (key: string) => {
    const next = available.includes(key) ? available.filter(k => k !== key) : [...available, key];
    update(next);
    warn("");
  };

  return <>
    <div className="spread">
      <div><p className="eyebrow">South Asian pharmacogenomics</p><h1>Panel review</h1></div>
      {result && <button onClick={() => exportReview(result)}>Export review ↓</button>}
    </div>
    <p>Compare a marker list with a study, then add a sample to check which sites have usable observations.</p>
    <div className="selectors">
      <label>Medication<select aria-label="Medication" value={drug} onChange={e => choose(e.target.value)}>
        {!topic && <option value={drug}>Unknown topic</option>}
        {library.topics.map(t => <option key={t.drug} value={t.drug}>{t.drug} · {t.genes.join(" / ")}</option>)}
      </select></label>
      <label>Sample<select aria-label="Sample" value={sample} onChange={e => setSample(e.target.value)}>
        <option value="">Marker list only</option>
        {local && <option value={initial}>Current local session</option>}
        {controls.samples.map(c => <option key={c.sample_key} value={c.sample_key}>Synthetic · {c.display_name}</option>)}
      </select></label>
    </div>
    {topic && <section className="introstrip">
      <p className="eyebrow">{topic.category} / {topic.genes.join(" + ")}</p>
      {result && <><p>{result.context}</p><a className="textlink" href={result.source} target="_blank" rel="noreferrer">{result.citation} ↗</a></>}
    </section>}
    <details className="inventory">
      <summary>Paste a panel’s marker IDs</summary>
      <p>Use up to 10,000 public rsIDs, separated by spaces, commas or new lines. Do not paste personal data or genotype files. Your list is sent to the API and stays selected across medications.</p>
      <form onSubmit={e => {
        e.preventDefault();
        const raw = String(new FormData(e.currentTarget).get("markers") || "").trim();
        const ids = raw.split(/[\s,]+/).filter(Boolean);
        if (!ids.length || ids.length > 10000 || ids.some(id => !/^rs[1-9][0-9]{0,14}$/.test(id))) {
          warn("Enter a list of valid rsIDs only. The current review is unchanged.");
          return;
        }
        update(ids); warn("");
      }}>
        <textarea name="markers" aria-label="Marker IDs" rows={3} maxLength={190000}
          placeholder={topic?.markers.slice(0,2).join(", ")} />
        <button className="primary">Apply marker list</button>
      </form>
      {inputError && <p role="alert">{inputError}</p>}
    </details>
    {inventory !== null && <div className="spread notice">
      <span>Custom panel active · {new Set(inventory).size} unique IDs</span>
      <button onClick={() => {update(null); warn("");}}>Reset to topic sites</button>
    </div>}
    {!state && <p role="status">Checking coverage…</p>}
    {state?.error && <p role="alert">{state.error} <Link className="textlink" href="/upload">Choose another sample</Link></p>}
    {result && <div className="review-grid">
      <section className="surface">
        <p className="eyebrow">01 / Assay coverage</p>
        <h2>{result.scope}</h2>
        <div className="metrics" aria-live="polite">
          <div><strong>{result.included} / {result.total}</strong>in panel</div>
          {result.observed !== null && <div><strong>{result.observed} / {result.total}</strong>observed</div>}
        </div>
        <p className="small">Uncheck a site to simulate a narrower panel. The source sample stays unchanged.</p>
        {result.sites.map(site => <label className="siterow" key={site.rsid}>
          <input type="checkbox" checked={available.includes(site.rsid)} aria-label={"Include " + site.rsid} onChange={() => change(site.rsid)}/>
          <span className="code">{site.rsid}<small>{site.gene} · {site.ref} → {site.alt}</small></span>
          <span className={site.state === "observed" ? "teal" : site.state === "inventory_only" ? "muted" : "amber"}>
            {site.genotype || (site.state === "inventory_only" ? "Included" : site.state.replaceAll("_"," "))}
          </span>
        </label>)}
        {inventory !== null && <p className="small">{result.outside_topic} {result.outside_topic === 1 ? "ID" : "IDs"} outside this topic · {result.duplicates} duplicate entries</p>}
        <h3 className={result.status==="incomplete" || result.status==="unresolved" ? "amber" : "teal"}>{statuses[result.status]}</h3>
        {result.patterns.map(p => <p key={p.gene}>{p.gene} · {p.pattern} · {p.phenotype}</p>)}
        {result.patterns.length > 0 && <p className="small">REF means reference bases at the tested sites. This pattern is an example, not a complete allele assignment.</p>}
        <p>{result.limit}</p>
        {sample && <Link className="textlink" href={"/report/" + encodeURIComponent(sample)}>Open original report →</Link>}
      </section>
      <Population data={result}/>
    </div>}
    <p className="small">{result?.warning} {library.release} · {library.storage === "postgres" ? "PostgreSQL snapshot" : "Bundled snapshot"} · {library.digest.slice(0,12)}</p>
  </>;
}

function Loader() {
  const [data, setData] = useState<[Catalog, Samples] | null>(null);
  const [error, fail] = useState("");
  useEffect(() => {
    const abort = new AbortController();
    const init = {signal:AbortSignal.any([abort.signal, AbortSignal.timeout(12000)])};
    Promise.all([request("panel/catalog", catalog, init), request("upload/samples", samples, init)])
      .then(d => { if (!abort.signal.aborted) setData(d); })
      .catch(e => { if (!abort.signal.aborted) fail(message(e)); });
    return () => abort.abort();
  }, []);
  if (error) return <p role="alert">Evidence unavailable. {error}</p>;
  if (!data) return <p role="status">Loading the evidence catalog…</p>;
  return <Workspace library={data[0]} controls={data[1]}/>;
}

export default function PanelPage() {
  return <main className="wrap report">
    <Suspense fallback={<p>Loading panel review…</p>}><Loader/></Suspense>
  </main>;
}
