import { useState, type FormEvent } from "react";
import { api } from "../api";
import { Card, Empty, ErrorBox, useAsync, useMarket } from "./ui";
import { SymbolPicker } from "./SymbolPicker";

function useUpload<T>() {
  const [result, setResult] = useState<T>();
  const [err, setErr] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  async function run(fn: () => Promise<T>) {
    setBusy(true); setErr(undefined); setResult(undefined);
    try { setResult(await fn()); } catch (x) { setErr(x); } finally { setBusy(false); }
  }
  return { result, err, busy, run };
}

export function BulkImport({ onDone }: { onDone: () => void }) {
  const { market } = useMarket();
  const u = useUpload<{ layout: string; symbols: number; inserted: number; updated: number }>();
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    form.set("market", market);
    u.run(() => api.upload("/import/bulk", form)).then(onDone);
  }
  return (
    <Card className="edit-only owner-only" title={`Bulk import (many symbols in one file) · ${market}`}>
      <form onSubmit={submit} className="grid gap-2">
        <div className="grid grid-cols-2 gap-2">
          <label className="field">Layout<select name="layout" className="input">
            <option value="auto">Auto-detect</option><option value="generic">Generic (symbol,date,open,…)</option>
            <option value="nse_udiff">NSE bhavcopy (UDiFF)</option><option value="nse_legacy">NSE bhavcopy (legacy)</option>
            <option value="nepse_price">NEPSE daily price export</option></select></label>
          <label className="field">CSV file<input name="file" type="file" accept=".csv,text/csv" required className="input" /></label>
        </div>
        <p className="text-[11px] text-ink-500">NSE files: only EQ/BE series are imported. Upload one daily file at a time; history builds up as you add days.</p>
        <div><button className="btn" disabled={u.busy}>{u.busy ? "Importing…" : "Import"}</button></div>
        {u.result && <div className="text-xs text-up">{u.result.layout}: {u.result.symbols} symbols, {u.result.inserted} new bars, {u.result.updated} updated.</div>}
        <ErrorBox error={u.err} />
      </form>
    </Card>
  );
}

export function FundamentalsImport() {
  const { market } = useMarket();
  const u = useUpload<{ updated: number; unknown_symbols: string[]; unknown_count: number }>();
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    form.set("market", market);
    u.run(() => api.upload("/import/fundamentals", form));
  }
  return (
    <Card className="edit-only owner-only" title={`Fundamentals import · ${market}`}>
      <form onSubmit={submit} className="grid gap-2">
        <div className="grid grid-cols-2 gap-2">
          <label className="field">Source (where the numbers came from)<input name="source" required maxLength={100} className="input" placeholder="e.g. company annual report FY2025" /></label>
          <label className="field">CSV file<input name="file" type="file" accept=".csv,text/csv" required className="input" /></label>
        </div>
        <p className="text-[11px] text-ink-500">Columns: symbol plus any of pe_ratio, pb_ratio, market_cap, sector, name. Only symbols already imported are updated.</p>
        <div><button className="btn" disabled={u.busy}>Import</button></div>
        {u.result && <div className="text-xs text-up">Updated {u.result.updated}. {u.result.unknown_count ? `Unknown symbols (${u.result.unknown_count}): ${u.result.unknown_symbols.join(", ")}` : ""}</div>}
        <ErrorBox error={u.err} />
      </form>
    </Card>
  );
}

export function HolidayCalendar() {
  const { market } = useMarket();
  const list = useAsync(() => api.get<{ id: number; date: string; description: string }[]>(`/holidays/${market}`), [market]);
  const u = useUpload<{ inserted: number; total: number }>();
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    u.run(() => api.upload(`/holidays/${market}/import`, form)).then(list.reload);
  }
  return (
    <Card className="edit-only owner-only" title={`Holiday calendar · ${market}`}>
      <form onSubmit={submit} className="flex flex-wrap gap-2 items-end mb-2">
        <label className="field">CSV (date,description)<input name="file" type="file" accept=".csv,text/csv" required className="input" /></label>
        <button className="btn" disabled={u.busy}>Import</button>
      </form>
      {u.result && <div className="text-xs text-up mb-2">{u.result.inserted} added, {u.result.total} total.</div>}
      <ErrorBox error={u.err} />
      {list.data?.length ? (
        <div className="max-h-56 overflow-y-auto"><table className="data"><tbody>
          {list.data.map((h) => <tr key={h.id}><td className="num">{h.date}</td><td>{h.description}</td>
            <td className="text-right"><button className="text-ink-500 hover:text-down" onClick={async () => { await api.del(`/holidays/${market}/${h.id}`); list.reload(); }}>remove</button></td></tr>)}
        </tbody></table></div>
      ) : <Empty>No holidays loaded. Use the exchange's official list.</Empty>}
    </Card>
  );
}

export function CorporateActions() {
  const { market } = useMarket();
  const [sym, setSym] = useState("");
  const list = useAsync(() => (sym ? api.get<{ id: number; ex_date: string; action_type: string; factor: number; note: string }[]>(`/corporate-actions/${market}/${sym}`) : Promise.resolve([])), [market, sym]);
  const [f, setF] = useState({ ex_date: "", action_type: "bonus", value: "", note: "" });
  const [err, setErr] = useState<unknown>();
  async function add() {
    setErr(undefined);
    try {
      await api.post("/corporate-actions", { market, symbol: sym, ex_date: f.ex_date, action_type: f.action_type, value: Number(f.value), note: f.note });
      setF({ ...f, value: "", note: "" }); list.reload();
    } catch (x) { setErr(x); }
  }
  return (
    <Card className="edit-only owner-only" title={`Corporate actions (price adjustment) · ${market}`}>
      <div className="flex flex-wrap gap-2 items-end">
        <label className="field">Symbol<SymbolPicker value={sym} onChange={setSym} /></label>
        <label className="field">Ex-date<input className="input" type="date" value={f.ex_date} onChange={(e) => setF({ ...f, ex_date: e.target.value })} /></label>
        <label className="field">Type<select className="input" value={f.action_type} onChange={(e) => setF({ ...f, action_type: e.target.value })}><option value="bonus">Bonus shares</option><option value="split">Split</option></select></label>
        <label className="field">{f.action_type === "bonus" ? "Bonus %" : "New shares per old"}<input className="input w-28" type="number" step="any" value={f.value} onChange={(e) => setF({ ...f, value: e.target.value })} /></label>
        <label className="field">Note<input className="input" maxLength={300} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
        <button className="btn" disabled={!sym || !f.ex_date || !f.value} onClick={add}>Add</button>
      </div>
      <p className="text-[11px] text-ink-500 mt-1">Prices before the ex-date are divided by the factor (10% bonus → 1.10; 2-for-1 split → 2). Rights issues are not supported yet. Paper/portfolio quantities are not changed automatically.</p>
      <div className="mt-2"><ErrorBox error={err} /></div>
      {sym && (list.data?.length ? (
        <table className="data mt-2"><tbody>
          {list.data.map((a) => <tr key={a.id}><td className="num">{a.ex_date}</td><td>{a.action_type}</td><td className="num">×{a.factor}</td><td>{a.note}</td>
            <td className="text-right"><button className="text-ink-500 hover:text-down" onClick={async () => { await api.del(`/corporate-actions/${a.id}`); list.reload(); }}>remove</button></td></tr>)}
        </tbody></table>
      ) : <Empty>No actions recorded for {sym}.</Empty>)}
    </Card>
  );
}
