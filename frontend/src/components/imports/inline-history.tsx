"use client";
import { useState } from "react";
type Batch = {batch_id:string;report_date:string;run_id:number|null;status:string;database_status:string|null;report_count:number;started_at_utc:string};
type History = {batches:Batch[];unreadable:number;total:number};
export function InlineHistory() {
  const [history,setHistory] = useState<History|null>(null);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  async function refresh() {
    setBusy(true); setError(""); setHistory(null);
    try {
      const response = await fetch("/api/imports/history",{headers:{"X-Import-Request":"1"},cache:"no-store",redirect:"error"});
      if (!response.ok) throw new Error();
      setHistory(await response.json());
    } catch {setError("History unavailable. Review the local backend log before retrying.");}
    finally {setBusy(false);}
  }
  return <section id="processing-history" className="scroll-mt-4 rounded-xl border border-slate-200 bg-white p-4 space-y-3">
    <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="font-bold">Processing history</h2><button type="button" disabled={busy} onClick={refresh} className="rounded-lg border border-blue-300 px-3 py-2 text-sm font-semibold text-blue-700">{busy?"Loading...":"Refresh batch history"}</button></div>
    <p className="text-xs text-slate-600">Read-only history. A failed batch may already have saved a database snapshot. Do not retry an unknown outcome blindly.</p>
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    {history && <><p className="text-xs text-slate-600">Showing {history.batches.length} of {history.total} batches. Unreadable manifests: {history.unreadable}</p><div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead><tr>{["Date","Batch","Snapshot","Status","Database","Reports"].map(label=><th key={label} className="border-b p-2">{label}</th>)}</tr></thead><tbody>{history.batches.map(b=><tr key={b.batch_id}><td className="p-2">{b.report_date}</td><td className="p-2 font-mono">{b.batch_id}</td><td className="p-2">{b.run_id??"-"}</td><td className={`p-2 font-semibold ${b.status==="FAILED"?"text-red-700":b.status==="COMPLETED"?"text-emerald-700":"text-slate-700"}`}>{b.status}</td><td className="p-2">{b.database_status??"-"}</td><td className="p-2">{b.report_count}</td></tr>)}</tbody></table></div></>}
  </section>;
}
