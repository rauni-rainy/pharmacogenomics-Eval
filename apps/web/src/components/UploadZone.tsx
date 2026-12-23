"use client";
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import AnalysisProgress from "./AnalysisProgress";
import { message } from "@/lib/api";
import { upload } from "@/lib/chunked-upload";

export default function UploadZone() {
  const router = useRouter();
  const controller = useRef<AbortController | null>(null);
  const [percent, setPercent] = useState<number | null>(null);
  const [error, setError] = useState("");
  return <section className="surface">
    <p className="eyebrow">Opt-in local mode</p>
    <h2>Test a synthetic file</h2>
    <p>Use a single-sample GRCh38 VCF with PASS records, gzip VCF, or a four-column TSV declaring GRCh38 and forward strand. Limit 32 MiB. Do not upload personal data.</p>
    <p>File bytes go to the local API for processing. The API keeps the report in memory for up to 15 minutes from initialization. Clear it sooner on the report page.</p>
    <form onSubmit={async event => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      const file = form.get("file");
      if (!(file instanceof File)) return;
      const abort = new AbortController();
      controller.current = abort;
      setError(""); setPercent(0);
      try {
        const sid = await upload(file, String(form.get("access")),
          AbortSignal.any([abort.signal,AbortSignal.timeout(120000)]), setPercent);
        router.push("/report/" + sid);
      } catch (e) {
        setError(abort.signal.aborted ? "Upload cancelled." : message(e));
        setPercent(null);
      }
    }}>
      <div className="actions">
        <input required type="file" name="file" accept=".vcf,.gz,.tsv,.txt" aria-label="Synthetic data" disabled={percent !== null}/>
        <input required type="password" name="access" autoComplete="off" placeholder="Local access key" aria-label="Local access key" disabled={percent !== null}/>
        <button disabled={percent !== null}>Check file</button>
      </div>
      {percent !== null && <AnalysisProgress value={percent} cancel={() => controller.current?.abort()}/>}
      {error && <p role="alert">{error}</p>}
    </form>
  </section>;
}
