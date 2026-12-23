export default function AnalysisProgress({value,cancel}:{value:number;cancel:()=>void}) {
  return <div className="actions">
    <progress value={value} max="1" aria-label="Upload progress"/>
    <span role="status">{value === 1 ? "Checking observations…" : Math.floor(value*100) + "% uploaded"}</span>
    <button type="button" onClick={cancel}>Cancel</button>
  </div>;
}
