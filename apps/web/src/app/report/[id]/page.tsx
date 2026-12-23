"use client";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useEffect, useState } from "react";
import { z } from "zod";
import EvidenceCard from "@/components/DrugResponseCard";
import { report, request, lookup, message, type Report } from "@/lib/api";

function Comparison({ data }: { data: Report }) {
  const [index, select] = useState(0);
  const row = data.comparisons[index];
  return <section className="surface context">
    <p className="eyebrow">Population context</p><h2>How common is this allele?</h2>
    <p>Study frequencies are independent of the selected sample. They cannot tell you a person’s ancestry or medication risk.</p>
    <div className="actions">{data.comparisons.map((r,i) =>
      <button key={r.rsid} aria-pressed={index === i} onClick={() => select(i)}>{r.rsid} · {r.allele}</button>
    )}</div>
    <h3>{row.gene} · {row.rsid} · {row.allele} allele</h3>
    {row.cohorts.map(c =>
      <div className="barrow" key={c.id}>
        <span>{c.label} <small>n = {c.cohort_size.toLocaleString("en-US")}</small></span>
        <div className="track"><div style={{ width: (c.frequency * 100) + "%" }} /></div>
        <b className="code">{Number((c.frequency * 100).toFixed(3))}%</b>
      </div>
    )}
    <p className="small">Bars use a 0–100% scale. The study reports rounded values, including zeros. Cohort sizes are not site-level allele counts.</p>
    <a className="textlink" href={row.source} target="_blank" rel="noreferrer">{row.label} ↗</a>
  </section>;
}

function ReferenceLookup({ id }: { id: string }) {
  const [result, show] = useState<z.infer<typeof lookup> | null>(null);
  const [error, fail] = useState("");
  const [busy, setBusy] = useState(false);
  return <section className="surface">
    <p className="eyebrow">Evidence library</p><h2>Look up a medication reference</h2>
    <p>Use an exact generic name or browse the medication list in Panel review. This lookup cannot check medication safety.</p>
    <form className="actions" onSubmit={async e => {
      e.preventDefault();
      const term = new FormData(e.currentTarget).get("topic");
      fail(""); show(null); setBusy(true);
      try {
        show(await request("report/medication-check", lookup, {
          method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({session_id:id,medications:[term]}), signal:AbortSignal.timeout(10000),
        }));
      } catch (e) { fail(message(e)); } finally { setBusy(false); }
    }}>
      <input required name="topic" maxLength={80} disabled={busy} placeholder="Generic name" aria-label="Generic medication name" onChange={() => { show(null); fail(""); }} />
      <button disabled={busy}>{busy ? "Checking…" : "Find reference"}</button>
    </form>
    {error && <p role="alert">Lookup unavailable. {error}</p>}
    {result?.items.map(item => <div key={item.query} role="status">
      <p>{{unsupported:"Outside this reference set. No assessment is available.",insufficient_evidence:"Sample evidence is insufficient to resolve a clinical result. Review coverage and limitations.",reference_only:"Reference available for this gene. No medication assessment was performed."}[item.state]}</p>
      {item.source && <a href={item.source} className="textlink" target="_blank" rel="noreferrer">{item.gene} publication ↗</a>}
      {item.drug && <p><Link className="textlink" href={"/panel?sample=" + encodeURIComponent(id) + "&drug=" + encodeURIComponent(item.drug)}>Review {item.drug} markers →</Link></p>}
    </div>)}
  </section>;
}

function ReportView({ id }: { id:string }) {
  const router = useRouter();
  const [data,setData] = useState<Report | null>(null);
  const [error,setError] = useState("");
  useEffect(() => {
    const abort = new AbortController();
    request("report/" + encodeURIComponent(id), report, {
      signal: AbortSignal.any([abort.signal, AbortSignal.timeout(15000)])
    }).then(d => { if (!abort.signal.aborted) setData(d); })
      .catch(e => { if (!abort.signal.aborted) setError(message(e)); });
    return () => abort.abort();
  }, [id]);

  if (error) return <section role="alert"><h2>Report unavailable</h2><p>{error}</p><Link className="textlink" href="/upload">Choose another example</Link></section>;
  if (!data) return <p role="status">Reading panel observations…</p>;
  return <>
    <p className="eyebrow">{data.sample_key ? "Synthetic sample" : "Local session · expires in 15 minutes"} / GRCh38 / {data.version}</p>
    <div className="spread"><h1>{data.title}</h1><a className="secondary" href={"/api/report/" + encodeURIComponent(id) + "/pdf"}>Download PDF ↓</a></div>
    <p>{data.limitation}</p>
    <Link className="textlink" href={"/panel?sample=" + encodeURIComponent(id)}>Review this sample by medication →</Link>
    {data.sample_key ? <nav className="actions" aria-label="Compare synthetic inputs">
      {[["complete","Complete"],["missing","Missing site"],["ambiguous","Unresolved phase"],["reference","All reference"]].map(([key,label]) =>
        <Link key={key} href={"/report/" + key} className="secondary" aria-current={key === id ? "page" : undefined}>{label}</Link>
      )}
    </nav> : <button onClick={async () => {
      try {
        await request("upload/" + encodeURIComponent(id), z.object({status:z.literal("deleted")}), {method:"DELETE"});
        router.replace("/upload");
      } catch (e) { setError(message(e)); }
    }}>Clear local report</button>}
    <div className="summary"><strong>{data.observed} / {data.required} sites</strong><span>{data.summary}</span></div>
    <div className="grid2">{data.gene_results.filter(g => g.status !== "coverage_only").map(g => <EvidenceCard key={g.gene} item={g}/>)}</div>
    <details><summary>View the five coverage-only genes</summary><div className="grid2">
      {data.gene_results.filter(g => g.status === "coverage_only").map(g => <EvidenceCard key={g.gene} item={g}/>)}
    </div></details>
    <Comparison data={data}/><ReferenceLookup id={id}/>
  </>;
}

export default function ReportPage() {
  const { id } = useParams<{ id: string }>();
  return <main className="wrap report"><ReportView id={id} key={id}/></main>;
}
