import { useState } from "react";
import { api } from "../api";
import { Card, Empty, ErrorBox, StatusBadge, useAsync, useMarket } from "../components/ui";
import { SymbolPicker } from "../components/SymbolPicker";

interface Kind { description: string; needs_threshold: boolean }
interface Rule { id: number; market: string; symbol: string; kind: string; description: string; threshold: number | null; note: string | null; active: boolean }
export interface AlertEvent { id: number; market: string; symbol: string; kind: string; bar_date: string; message: string; data_status: string; read: boolean; created_at: string }

export default function Alerts() {
  const { market } = useMarket();
  const kinds = useAsync(() => api.get<Record<string, Kind>>("/alerts/kinds"), []);
  const rules = useAsync(() => api.get<Rule[]>("/alerts/rules"), []);
  const events = useAsync(() => api.get<{ unread: number; events: AlertEvent[] }>("/alerts/events"), []);
  const [symbol, setSymbol] = useState("");
  const [kind, setKind] = useState("price_above");
  const [threshold, setThreshold] = useState("");
  const [note, setNote] = useState("");
  const [err, setErr] = useState<unknown>();
  const reload = () => { rules.reload(); events.reload(); window.dispatchEvent(new Event("hub:alerts")); };
  const needs = kinds.data?.[kind]?.needs_threshold ?? true;

  async function add() {
    setErr(undefined);
    try {
      await api.post("/alerts/rules", { market, symbol, kind, threshold: needs ? Number(threshold) : null, note: note || null });
      setThreshold(""); setNote(""); reload();
    } catch (x) { setErr(x); }
  }
  async function act(fn: () => Promise<unknown>) { setErr(undefined); try { await fn(); reload(); } catch (x) { setErr(x); } }

  return (
    <div className="space-y-3">
      <Card className="edit-only" title={`New alert · ${market}`}>
        <div className="flex flex-wrap gap-2 items-end">
          <label className="field">Symbol<SymbolPicker value={symbol} onChange={setSymbol} /></label>
          <label className="field">Condition<select className="input" value={kind} onChange={(e) => setKind(e.target.value)}>
            {Object.entries(kinds.data ?? {}).map(([k, v]) => <option key={k} value={k}>{v.description}</option>)}</select></label>
          {needs && <label className="field">Threshold<input className="input w-28" type="number" step="any" value={threshold} onChange={(e) => setThreshold(e.target.value)} /></label>}
          <label className="field">Note<input className="input w-48" maxLength={200} value={note} onChange={(e) => setNote(e.target.value)} /></label>
          <button className="btn" disabled={!symbol || (needs && !threshold)} onClick={add}>Add alert</button>
        </div>
        <p className="text-[11px] text-ink-500 mt-2">Alerts are checked on the latest <b>stored</b> daily bar, automatically after every data import, or with “Check now”. They show here, and as pop-ups if you turn them on in Settings. Nothing is emailed.</p>
        <div className="mt-2"><ErrorBox error={err} /></div>
      </Card>
      <Card title={`Triggered · ${events.data?.unread ?? 0} unread`} right={<div className="flex gap-2">
        <button className="edit-only btn-ghost text-[11px] py-0.5" onClick={() => act(() => api.post("/alerts/evaluate", {}))}>Check now</button>
        <button className="edit-only btn-ghost text-[11px] py-0.5" onClick={() => act(() => api.post("/alerts/events/read", {}))}>Mark all read</button>
        <a className="btn-ghost text-[11px] py-0.5" href="/api/export/alerts.csv">CSV</a></div>}>
        {events.data?.events.length ? <table className="data"><thead><tr><th>Bar date</th><th>Market</th><th>Symbol</th><th>Message</th><th>Data</th></tr></thead><tbody>
          {events.data.events.map((e) => <tr key={e.id} className={e.read ? "text-ink-500" : "font-semibold"}><td>{e.bar_date}</td><td>{e.market}</td><td>{e.symbol}</td>
            <td className="whitespace-normal!">{e.message}</td><td><StatusBadge status={e.data_status} /></td></tr>)}
        </tbody></table> : <Empty>No alerts triggered yet.</Empty>}
      </Card>
      <Card title="Rules">
        {rules.data?.length ? <table className="data"><thead><tr><th>Market</th><th>Symbol</th><th>Condition</th><th>Threshold</th><th>Note</th><th>Status</th><th></th></tr></thead><tbody>
          {rules.data.map((r) => <tr key={r.id}><td>{r.market}</td><td>{r.symbol}</td><td>{r.description}</td><td className="num">{r.threshold ?? "—"}</td><td>{r.note}</td>
            <td>{r.active ? <span className="text-up">active</span> : <span className="text-ink-500">paused</span>}</td>
            <td className="edit-only flex gap-1"><button className="btn-ghost text-[11px] py-0" onClick={() => act(() => api.patch(`/alerts/rules/${r.id}`, { active: !r.active }))}>{r.active ? "Pause" : "Resume"}</button>
              <button className="btn-ghost text-[11px] py-0 text-down" onClick={() => act(() => api.del(`/alerts/rules/${r.id}`))}>Delete</button></td></tr>)}
        </tbody></table> : <Empty>No alert rules yet.</Empty>}
      </Card>
    </div>
  );
}
