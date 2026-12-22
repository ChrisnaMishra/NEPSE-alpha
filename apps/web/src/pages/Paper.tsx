import { useState } from "react";
import { api, fmt } from "../api";
import { Card, Empty, ErrorBox, Stat, StatusBadge, tone, toneClass, useAsync, useMarket } from "../components/ui";
import { SymbolPicker } from "../components/SymbolPicker";

interface Position { symbol: string; quantity: number; avg_cost: number; last_price: number | null; price_date: string | null; data_status: string | null; market_value: number | null; unrealized_pnl: number | null }
interface Account { id: number; name: string; market: string; currency: string; initial_cash: number; cash: number; market_value: number; equity: number; realized_pnl: number; unrealized_pnl: number; total_return: number; fees_paid: number; positions: Position[] }
interface Order { id: number; symbol: string; side: string; quantity: number; fill_price: number; fees: number; realized_pnl: number; fill_type: string; price_bar_date: string; price_data_status: string; created_at: string }

export default function Paper() {
  const { market } = useMarket();
  const accounts = useAsync(() => api.get<Account[]>("/paper/accounts"), []);
  const acct = (accounts.data ?? []).find((a) => a.market === market);
  const orders = useAsync(() => (acct ? api.get<Order[]>(`/paper/accounts/${acct.id}/orders`) : Promise.resolve([] as Order[])), [acct?.id, acct?.cash]);
  const [cash, setCash] = useState("1000000");
  const [sym, setSym] = useState("");
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [qty, setQty] = useState(market === "NP" ? "10" : "1");
  const [err, setErr] = useState<unknown>();
  const [msg, setMsg] = useState<string>();

  async function create() {
    setErr(undefined);
    try { await api.post("/paper/accounts", { name: `${market} paper account`, market, initial_cash: Number(cash) }); accounts.reload(); }
    catch (x) { setErr(x); }
  }
  async function order() {
    if (!acct) return;
    setErr(undefined); setMsg(undefined);
    try {
      const o = await api.post<Order & { fee_breakdown: { total: number } }>(`/paper/accounts/${acct.id}/orders`, { symbol: sym, side, quantity: Number(qty) });
      setMsg(`${o.fill_type}: ${o.side} ${o.quantity} ${o.symbol} @ ${fmt.num(o.fill_price)} (close of ${o.price_bar_date}, ${o.price_data_status}); fees ${fmt.num(o.fees)}`);
      accounts.reload();
    } catch (x) { setErr(x); }
  }

  if (!acct) return (
    <Card title={`Paper trading · ${market}`}>
      <div className="flex gap-2 items-end"><label className="field">Virtual starting cash<input className="input" type="number" value={cash} onChange={(e) => setCash(e.target.value)} /></label>
        <button className="btn" onClick={create}>Create paper account</button></div>
      <ErrorBox error={err} />
    </Card>
  );
  return (
    <div className="space-y-3">
      <div className="border border-accent/40 bg-accent/10 text-blue-200 rounded px-3 py-2 text-xs">PAPER TRADING. Orders fill virtually at the latest recorded close, with market fee estimates. No real orders are ever sent.</div>
      <Card title={acct.name}>
        <div className="grid grid-cols-2 sm:grid-cols-4 xl:grid-cols-7 gap-3">
          <Stat label="Equity" value={fmt.num(acct.equity, 0)} sub={acct.currency} /><Stat label="Cash" value={fmt.num(acct.cash, 0)} />
          <Stat label="Positions" value={fmt.num(acct.market_value, 0)} /><Stat label="Total return" value={fmt.pct(acct.total_return)} tone={tone(acct.total_return)} />
          <Stat label="Realised P/L" value={fmt.num(acct.realized_pnl)} tone={tone(acct.realized_pnl)} /><Stat label="Unrealised P/L" value={fmt.num(acct.unrealized_pnl)} tone={tone(acct.unrealized_pnl)} />
          <Stat label="Fees paid" value={fmt.num(acct.fees_paid)} />
        </div>
      </Card>
      <Card className="edit-only" title="Order ticket">
        <div className="flex flex-wrap gap-2 items-end">
          <label className="field">Symbol<SymbolPicker value={sym} onChange={setSym} /></label>
          <label className="field">Side<select className="input" value={side} onChange={(e) => setSide(e.target.value as "BUY" | "SELL")}><option>BUY</option><option>SELL</option></select></label>
          <label className="field">Quantity{market === "NP" && " (lot 10)"}<input className="input w-28" type="number" value={qty} onChange={(e) => setQty(e.target.value)} /></label>
          <button className={`btn ${side === "SELL" ? "bg-down hover:bg-red-500" : ""}`} disabled={!sym} onClick={order}>Place paper {side}</button>
        </div>
        {msg && <div className="text-xs text-up mt-2">{msg}</div>}
        <div className="mt-2"><ErrorBox error={err} /></div>
      </Card>
      <Card title="Holdings">
        {acct.positions.length ? <table className="data"><thead><tr><th>Symbol</th><th>Qty</th><th>Avg cost (incl. fees)</th><th>Last</th><th>Value</th><th>Unrealised</th><th>Price date</th><th>Data</th></tr></thead><tbody>
          {acct.positions.map((p) => <tr key={p.symbol}><td>{p.symbol}</td><td className="num">{p.quantity}</td><td className="num">{fmt.num(p.avg_cost)}</td><td className="num">{fmt.num(p.last_price)}</td>
            <td className="num">{fmt.num(p.market_value)}</td><td className={`num ${toneClass(p.unrealized_pnl)}`}>{fmt.num(p.unrealized_pnl)}</td><td>{p.price_date}</td><td><StatusBadge status={p.data_status} /></td></tr>)}
        </tbody></table> : <Empty>No positions.</Empty>}
      </Card>
      <Card title="Transaction history">
        {orders.data?.length ? <table className="data"><thead><tr><th>#</th><th>Time</th><th>Side</th><th>Symbol</th><th>Qty</th><th>Fill</th><th>Fees</th><th>Realised</th><th>Fill type</th><th>Price bar</th></tr></thead><tbody>
          {orders.data.map((o) => <tr key={o.id}><td>{o.id}</td><td className="text-ink-500">{o.created_at.slice(0, 19).replace("T", " ")}</td><td className={o.side === "BUY" ? "text-up" : "text-down"}>{o.side}</td>
            <td>{o.symbol}</td><td className="num">{o.quantity}</td><td className="num">{fmt.num(o.fill_price)}</td><td className="num">{fmt.num(o.fees)}</td>
            <td className={`num ${toneClass(o.realized_pnl)}`}>{o.side === "SELL" ? fmt.num(o.realized_pnl) : "—"}</td><td className="text-[10px]">{o.fill_type}</td><td>{o.price_bar_date} <StatusBadge status={o.price_data_status} /></td></tr>)}
        </tbody></table> : <Empty>No orders yet.</Empty>}
      </Card>
    </div>
  );
}
