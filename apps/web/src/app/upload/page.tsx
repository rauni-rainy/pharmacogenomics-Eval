"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { z } from "zod";
import UploadZone from "@/components/UploadZone";
import { message, request, samples } from "@/lib/api";

export default function SamplesPage() {
  const [data,setData] = useState<z.infer<typeof samples> | null>(null);
  const [error,setError] = useState("");
  useEffect(() => {
    const abort = new AbortController();
    request("upload/samples", samples, {signal: AbortSignal.any([abort.signal, AbortSignal.timeout(10000)])})
      .then(setData).catch(e => { if (!abort.signal.aborted) setError(message(e)); });
    return () => abort.abort();
  }, []);
  return <main className="wrap report">
    <p className="eyebrow">Sample library / GRCh38</p>
    <h1>Start with evidence.</h1>
    <p>Open an example or download the same synthetic data in two formats.</p>
    {error ? <p role="alert">Could not load examples. {error}</p> : !data && <p role="status">Loading examples…</p>}
    <div className="grid2">
      {data?.samples.map(item => <article className="surface" key={item.sample_key}>
        <h2>{item.display_name}</h2>
        <p>{item.description}</p>
        <div className="actions">
          <Link className="primary" href={"/report/" + item.sample_key}>Open report →</Link>
          {["vcf","tsv"].map(fmt => <a key={fmt} className="textlink" href={"/api/upload/samples/" + item.sample_key + "/" + fmt}>{fmt.toUpperCase()} ↓</a>)}
        </div>
      </article>)}
    </div>
    {data && (data.uploads_enabled ? <UploadZone/> : <p className="small">Synthetic demo mode · File uploads are disabled on the server.</p>)}
  </main>;
}
