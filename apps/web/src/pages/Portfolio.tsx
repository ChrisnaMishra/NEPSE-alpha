import { useState } from "react";
import { api, fmt } from "../api";
import { Card, Empty, ErrorBox, Stat, StatusBadge, tone, toneClass, useAsync, useMarket } from "../components/ui";
import { SymbolPicker } from "../components/SymbolPicker";
import { ImportShares } from "../components/ImportShares";

interface H { id: number; symbol: string; market: string; currency: string; sector: string; quantity: number; avg_price: number; cost: number; last_price: number | null; price_date: string | null; data_status: string; market_value: number | null; unrealized_pnl: number | null; unrealized_pct: number | null }
interface P { holdings: H[]; totals_by_currency: Record<string, { cost: number; market_value: number | null; unrealized_pnl: number | null; unpriced: number; sector_weights: Record<string, number> }>; risk: null | { annualized_volatility: number; var_95_1d: number; largest_position_weight: number; note: string } }

export default function Portfolio() {
  const { market } = useMarket();
  const p = useAsync(() => api.get<P>("/portfolio"), []);
  const [f, setF] = useState({ symbol: "", quantity: "", avg_price: "", purchase_date: "" });
  const [err, setErr] = useState<unknown>();
  async function add() {
    setErr(undefined);
    try {
      await api.post("/portfolio/holdings", { market, symbol: f.symbol, quantity: Number(f.quantity), avg_price: Number(f.avg_price), purchase_date: f.purchase_date || null });
      setF({ symbol: "", quantity: "", avg_price: "", purchase_date: "" }); p.reload();
    } catch (x) { setErr(x); }
  }
  async function remove(id: number) { await api.del(`/portfolio/holdings/${id}`); p.reload(); }
  return (
    <div className="space-y-3">
      <ImportShares onDone={p.reload} />
      <Card className="edit-only" title="Add an existing holding (tracking only)">
        <div className="flex flex-wrap gap-2 items-end">
          <label className="field">Symbol ({market})<SymbolPicker all value={f.symbol} onChange={(s) => setF({ ...f, symbol: s })} /></label>
          <label className="field">Quantity<input className="input w-28" type="number" value={f.quantity} onChange={(e) => setF({ ...f, quantity: e.target.value })} /></label>
          <label className="field">Avg purchase price<input className="input w-32" type="number" step="any" value={f.avg_price} onChange={(e) => setF({ ...f, avg_price: e.target.value })} /></label>
          <label className="field">Purchase date<input className="input" type="date" value={f.purchase_date} onChange={(e) => setF({ ...f, purchase_date: e.target.value })} /></label>
          <button className="btn" disabled={!f.symbol} onClick={add}>Add</button>
        </div>
        <div className="mt-2"><ErrorBox error={err} /></div>
      </Card>
      <div className="grid gap-3 md:grid-cols-3">
        {Object.entries(p.data?.totals_by_currency ?? {}).map(([c, t]) => (
          <Card key={c} title={`Totals · ${c}`}>
            <div className="flex flex-wrap gap-x-5 gap-y-2"><Stat label="Cost" value={fmt.num(t.cost, 0)} /><Stat label="Value" value={fmt.num(t.market_value, 0)} /><Stat label="Unrealised" value={fmt.num(t.unrealized_pnl, 0)} tone={tone(t.unrealized_pnl)} /></div>
            {t.unpriced > 0 && <div className="mt-2 text-xs text-warn">{t.unpriced} without price data yet. Not counted in value or profit.</div>}
            <div className="mt-2 text-xs">{Object.entries(t.sector_weights).map(([s, w]) => (
              <div key={s} className="flex items-center gap-2"><span className="w-28 truncate">{s}</span><div className="flex-1 h-1.5 bg-ink-800 rounded"><div className="h-1.5 bg-accent rounded" style={{ width: `${w * 100}%` }} /></div><span className="num w-12 text-right">{fmt.pct(w, 0).replace("+", "")}</span></div>
            ))}</div>
          </Card>
        ))}
        {p.data?.risk && <Card title="Portfolio risk">
          <div className="grid grid-cols-3 gap-2"><Stat label="Ann. volatility" value={fmt.pct(p.data.risk.annualized_volatility, 1).replace("+", "")} /><Stat label="1d VaR 95%" value={fmt.pct(p.data.risk.var_95_1d).replace("+", "")} /><Stat label="Largest weight" value={fmt.pct(p.data.risk.largest_position_weight, 0).replace("+", "")} /></div>
          <div className="text-[10px] text-ink-500 mt-2">{p.data.risk.note}</div></Card>}
      </div>
      <Card title="Holdings">
        {p.data?.holdings.length ? <div className="overflow-x-auto"><table className="data"><thead><tr>{["Symbol", "Mkt", "Sector", "Qty", "Avg price", "Cost", "Last", "Value", "P/L", "P/L %", "Price date", "Data", ""].map((h) => <th key={h}>{h}</th>)}</tr></thead><tbody>
          {p.data.holdings.map((h) => <tr key={h.id}><td className="font-semibold">{h.symbol}</td><td>{h.market}</td><td>{h.sector}</td><td className="num">{h.quantity}</td><td className="num">{fmt.num(h.avg_price)}</td>
            <td className="num">{fmt.num(h.cost)}</td><td className="num">{fmt.num(h.last_price)}</td><td className="num">{fmt.num(h.market_value)}</td>
            <td className={`num ${toneClass(h.unrealized_pnl)}`}>{fmt.num(h.unrealized_pnl)}</td><td className={`num ${toneClass(h.unrealized_pct)}`}>{fmt.pct(h.unrealized_pct)}</td>
            <td>{h.price_date ?? "—"}</td><td><StatusBadge status={h.data_status} /></td><td><button className="edit-only text-ink-500 hover:text-down" onClick={() => remove(h.id)}>remove</button></td></tr>)}
        </tbody></table></div> : <Empty>No holdings recorded.</Empty>}
        <div className="edit-only owner-only text-[10px] text-ink-500 mt-2">Benchmark comparison needs index data. Import an index CSV on the Markets page.</div>
      </Card>
    </div>
  );
}
