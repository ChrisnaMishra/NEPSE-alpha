import { useState } from "react";
import { api, fmt, type Snapshot } from "../api";
import { Card, Empty, ErrorBox, StatusBadge, toneClass, useAsync, useMarket } from "../components/ui";
import { SymbolPicker } from "../components/SymbolPicker";

export default function Watchlist() {
  const { market } = useMarket();
  const w = useAsync(() => api.get<{ id: number; symbol: string; market: string; note: string; snapshot: Snapshot | null }[]>("/watchlist"), []);
  const [sym, setSym] = useState("");
  const [note, setNote] = useState("");
  const [err, setErr] = useState<unknown>();
  async function add() {
    setErr(undefined);
    try { await api.post("/watchlist", { market, symbol: sym, note }); setSym(""); setNote(""); w.reload(); } catch (x) { setErr(x); }
  }
  return (
    <div className="space-y-3">
      <Card className="edit-only" title="Add to watchlist">
        <div className="flex flex-wrap gap-2 items-end"><SymbolPicker all value={sym} onChange={setSym} />
          <input className="input" placeholder="Note" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
          <button className="btn" disabled={!sym} onClick={add}>Add</button></div>
        <div className="mt-2"><ErrorBox error={err} /></div>
      </Card>
      <Card title="Watchlist (all markets)">
        {w.data?.length ? <table className="data"><thead><tr>{["Symbol", "Mkt", "Close", "Chg", "RSI", "20d", "Trend", "Note", "Data", "As of", ""].map((h) => <th key={h}>{h}</th>)}</tr></thead><tbody>
          {w.data.map((i) => <tr key={i.id}><td className="font-semibold">{i.symbol}</td><td>{i.market}</td><td className="num">{fmt.num(i.snapshot?.close)}</td>
            <td className={`num ${toneClass(i.snapshot?.change_pct)}`}>{fmt.pct(i.snapshot?.change_pct)}</td><td className="num">{fmt.num(i.snapshot?.rsi14, 1)}</td>
            <td className={`num ${toneClass(i.snapshot?.roc20)}`}>{fmt.pct(i.snapshot?.roc20, 1)}</td><td>{i.snapshot?.trend ?? "—"}</td><td className="text-ink-300">{i.note}</td>
            <td><StatusBadge status={i.snapshot?.data_status} /></td><td className="text-ink-500">{i.snapshot?.date}</td>
            <td><button className="edit-only text-ink-500 hover:text-down" onClick={async () => { await api.del(`/watchlist/${i.id}`); w.reload(); }}>remove</button></td></tr>)}
        </tbody></table> : <Empty>Empty.</Empty>}
      </Card>
    </div>
  );
}
