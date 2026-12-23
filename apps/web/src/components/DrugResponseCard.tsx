import type { Gene } from "@/lib/api";

export default function EvidenceCard({ item }: { item: Gene }) {
  const matched = item.status === "panel_pattern";
  const withheld = item.status === "indeterminate";
  const count = item.observations.filter(row => row.state === "observed").length;
  return <article className="surface">
    <div className="spread"><h2>{item.gene}</h2><span className="code">{count} / {item.observations.length} sites</span></div>
    <h3 className={withheld ? "amber" : matched ? "teal" : "muted"}>
      {matched ? "Example · " + item.phenotype + " · " + item.diplotype : withheld ? "Pattern withheld" : "Coverage only"}
    </h3>
    <p>{item.explanation}</p>
    <div className="scroll">
      <table>
        <thead><tr><th>Marker</th><th>Ref → Alt</th><th>Observed</th></tr></thead>
        <tbody>{item.observations.map(row =>
          <tr key={row.rsid}>
            <td>{row.rsid}<small>{row.position}</small></td>
            <td>{row.ref} → {row.alt}</td>
            <td className={row.genotype ? "" : "amber"}>{row.genotype || row.state.replaceAll("_"," ")}</td>
          </tr>
        )}</tbody>
      </table>
    </div>
    {item.source && <a className="textlink" href={item.source} target="_blank" rel="noreferrer">CPIC phenotype table ↗</a>}
  </article>;
}
