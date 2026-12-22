import { useState } from "react";
import { api } from "../api";
import { Card, ErrorBox } from "./ui";

interface Row { symbol: string; quantity: number; avg_price: number | null; saved_quantity: number | null; saved_avg_price: number | null }
interface Preview { rows: Row[]; skipped: string[]; not_in_list: string[] }
type Choice = Row & { use: boolean; price: string };

const validPrice = (p: string) => Number(p) > 0;

/** MeroShare/TMS table -> check the list -> save. The pasted table itself is never stored. */
export function ImportShares({ onDone }: { onDone: () => void }) {
  const [text, setText] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [fileKey, setFileKey] = useState(0);
  const [rows, setRows] = useState<Choice[]>();
  const [info, setInfo] = useState<Preview>();
  const [done, setDone] = useState("");
  const [err, setErr] = useState<unknown>();
  const [busy, setBusy] = useState(false);

  async function run(fn: () => Promise<void>) {
    setBusy(true); setErr(undefined); setDone("");
    try { await fn(); } catch (x) { setErr(x); } finally { setBusy(false); }
  }
  const check = () => run(async () => {
    const tables = await Promise.all(files.map((f) => f.text()));
    if (text.trim()) tables.push(text);
    const p = await api.post<Preview>("/portfolio/import/preview", { tables });
    setInfo(p);
    setRows(p.rows.map((r) => ({ ...r, use: true, price: String(r.avg_price ?? r.saved_avg_price ?? "") })));
  });
  const reset = () => { setRows(undefined); setInfo(undefined); setText(""); setFiles([]); setFileKey((k) => k + 1); setErr(undefined); };
  const chosen = rows?.filter((r) => r.use) ?? [];
  const ready = chosen.filter((r) => validPrice(r.price));
  const save = () => run(async () => {
    const r = await api.post<{ added: number; updated: number }>("/portfolio/import", {
      rows: ready.map((x) => ({ symbol: x.symbol, quantity: x.quantity, avg_price: Number(x.price) })),
    });
    reset();
    setDone(`Saved. ${r.added} added, ${r.updated} updated.`);
    onDone();
  });
  const change = (symbol: string, c: Partial<Choice>) => setRows((rs) => rs?.map((r) => (r.symbol === symbol ? { ...r, ...c } : r)));

  return (
    <Card className="edit-only" title="Import my shares · Nepal">
      {!rows ? (
        <div className="grid gap-2">
          <p className="text-xs text-ink-300">In MeroShare, download <b>My Shares</b> and <b>My WACC</b> as CSV and choose both files. My Shares has how many you own; My WACC has what you paid. You can also copy a holdings table from MeroShare or TMS and paste it.</p>
          <label className="field">CSV files<input key={fileKey} className="input" type="file" multiple accept=".csv,.txt,text/csv,text/plain" onChange={(e) => setFiles([...(e.target.files ?? [])])} /></label>
          <label className="field">Or paste a table<textarea className="input num normal-case" rows={4} value={text} onChange={(e) => setText(e.target.value)} placeholder={"Scrip   Current Balance\nNABIL   10"} /></label>
          <div><button className="btn" disabled={busy || (!files.length && !text.trim())} onClick={check}>{busy ? "Reading…" : "Check my shares"}</button></div>
          <p className="text-[11px] text-ink-500">Nothing is saved until you confirm. Never paste a password or PIN here.</p>
        </div>
      ) : (
        <div className="grid gap-2">
          <p className="text-xs text-ink-300">Check the list, then save. Type the average price where it is missing.</p>
          <div className="overflow-x-auto"><table className="data"><thead><tr>{["Use", "Symbol", "Shares", "Avg price (NPR)", "In the app now"].map((h) => <th key={h}>{h}</th>)}</tr></thead><tbody>
            {rows.map((r) => <tr key={r.symbol}>
              <td><input type="checkbox" aria-label={`Import ${r.symbol}`} checked={r.use} onChange={(e) => change(r.symbol, { use: e.target.checked })} /></td>
              <td className="font-semibold">{r.symbol}</td><td className="num">{r.quantity.toLocaleString()}</td>
              <td><input className={`input w-28 num ${r.use && !validPrice(r.price) ? "border-warn" : ""}`} type="number" min="0" step="any" aria-label={`Average price of ${r.symbol}`} value={r.price} onChange={(e) => change(r.symbol, { price: e.target.value })} /></td>
              <td className="num text-ink-300">{r.saved_quantity == null ? "new" : `${r.saved_quantity.toLocaleString()} at ${r.saved_avg_price}`}</td></tr>)}
          </tbody></table></div>
          {chosen.length > ready.length && <p className="text-xs text-warn">{chosen.length - ready.length} without a price will not be saved.</p>}
          {!!info?.skipped.length && <p className="text-xs text-warn">Could not read: {info.skipped.join(", ")}</p>}
          {!!info?.not_in_list.length && <p className="text-xs text-ink-300">In the app but not in this list: {info.not_in_list.join(", ")}. They stay saved. If you sold them, remove them under Holdings.</p>}
          <div className="flex gap-2"><button className="btn" disabled={busy || !ready.length} onClick={save}>{busy ? "Saving…" : `Save ${ready.length} ${ready.length === 1 ? "company" : "companies"}`}</button><button className="btn-ghost" disabled={busy} onClick={reset}>Start again</button></div>
        </div>
      )}
      <div className="mt-2 grid gap-2">{done && <div role="status" className="text-xs text-up">{done}</div>}<ErrorBox error={err} /></div>
    </Card>
  );
}
