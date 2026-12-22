import { useMemo, useState } from "react";
import { api, downloadCsv, fmt } from "../api";
import { Card, Empty, ErrorBox, Stat, tone, toneClass, useAsync, useMarket } from "../components/ui";
import { SymbolPicker } from "../components/SymbolPicker";
import { EquityChart } from "../components/Charts";
import { PortfolioBacktest } from "../components/PortfolioBacktest";

type Metrics = Record<string, number | null>;
interface Result {
  symbol: string; strategy: string; metrics: Metrics; benchmark: { name: string; metrics: Metrics }; fees_paid: number; disclaimer: string;
  period: { start: string; end: string }; assumptions: Record<string, unknown>;
  equity_curve: { date: string; equity: number }[]; benchmark_curve: { date: string; equity: number }[];
  trades: { entry_date: string; entry_price: number; exit_date: string; exit_price: number; quantity: number; pnl: number; return_pct: number }[];
}

export const METRIC_ROWS: [string, string, "pct" | "num" | "int"][] = [
  ["total_return", "Total return", "pct"], ["annualized_return", "Annualised return", "pct"], ["max_drawdown", "Max drawdown", "pct"],
  ["sharpe_ratio", "Sharpe", "num"], ["sortino_ratio", "Sortino", "num"], ["win_rate", "Win rate", "pct"],
  ["profit_factor", "Profit factor", "num"], ["num_trades", "Trades", "int"], ["avg_trade_pnl", "Avg trade P/L", "num"],
];
export const showMetric = (v: number | null | undefined, k: "pct" | "num" | "int") => (k === "pct" ? fmt.pct(v) : fmt.num(v, k === "int" ? 0 : 2));

function SingleBacktest() {
  const { market } = useMarket();
  const strategies = useAsync(() => api.get<Record<string, { params: Record<string, number>; description: string }>>("/backtest/strategies"), []);
  const [sym, setSym] = useState("");
  const [strategy, setStrategy] = useState("sma_crossover");
  const [params, setParams] = useState<Record<string, string>>({});
  const [form, setForm] = useState({ start: "", end: "", initial_capital: "100000", use_market_fees: true, cost_bps: "10", slippage_bps: "5" });
  const [res, setRes] = useState<Result>();
  const [err, setErr] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const spec = strategies.data?.[strategy];

  async function run() {
    setBusy(true); setErr(undefined);
    try {
      const p = Object.fromEntries(Object.entries({ ...spec?.params, ...params }).map(([k, v]) => [k, Number(v)]));
      setRes(await api.post<Result>("/backtest", {
        market, symbol: sym, strategy, params: p, start: form.start || null, end: form.end || null,
        initial_capital: Number(form.initial_capital), use_market_fees: form.use_market_fees,
        cost_bps: Number(form.cost_bps), slippage_bps: Number(form.slippage_bps),
      }));
    } catch (x) { setErr(x); } finally { setBusy(false); }
  }
  const series = useMemo(() => (res ? [
    { name: "Strategy", color: "#3b82f6", points: res.equity_curve },
    { name: "Buy & hold", color: "#9aa5b5", points: res.benchmark_curve },
  ] : []), [res]);

  return (
    <div className="space-y-3">
      <Card title="Backtest setup">
        <div className="grid gap-2 grid-cols-2 md:grid-cols-4 xl:grid-cols-8 items-end">
          <label className="field col-span-2">Symbol<SymbolPicker value={sym} onChange={setSym} /></label>
          <label className="field">Strategy<select className="input" value={strategy} onChange={(e) => { setStrategy(e.target.value); setParams({}); }}>
            {Object.keys(strategies.data ?? {}).map((s) => <option key={s}>{s}</option>)}</select></label>
          {Object.entries(spec?.params ?? {}).map(([k, v]) => (
            <label key={k} className="field">{k}<input className="input" type="number" value={params[k] ?? String(v)} onChange={(e) => setParams({ ...params, [k]: e.target.value })} /></label>
          ))}
          <label className="field">Start<input className="input" type="date" value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} /></label>
          <label className="field">End<input className="input" type="date" value={form.end} onChange={(e) => setForm({ ...form, end: e.target.value })} /></label>
          <label className="field">Capital<input className="input" type="number" value={form.initial_capital} onChange={(e) => setForm({ ...form, initial_capital: e.target.value })} /></label>
          <label className="field">Costs<select className="input" value={String(form.use_market_fees)} onChange={(e) => setForm({ ...form, use_market_fees: e.target.value === "true" })}>
            <option value="true">Market fee model</option><option value="false">Flat bps</option></select></label>
          {!form.use_market_fees && <label className="field">Cost bps<input className="input" type="number" value={form.cost_bps} onChange={(e) => setForm({ ...form, cost_bps: e.target.value })} /></label>}
          <label className="field">Slippage bps<input className="input" type="number" value={form.slippage_bps} onChange={(e) => setForm({ ...form, slippage_bps: e.target.value })} /></label>
          <button className="btn h-7" disabled={!sym || busy} onClick={run}>{busy ? "Running…" : "Run backtest"}</button>
        </div>
        {spec && <div className="text-[11px] text-ink-500 mt-2">{spec.description}</div>}
      </Card>
      <ErrorBox error={err} />
      {res ? (
        <>
          <div className="border border-warn/40 bg-warn/10 text-amber-200 rounded px-3 py-2 text-xs">{res.disclaimer}</div>
          <div className="grid gap-3 xl:grid-cols-3">
            <Card title={`Equity curve · ${res.period.start} → ${res.period.end}`} className="xl:col-span-2"><EquityChart series={series} /></Card>
            <Card title="Metrics vs benchmark">
              <table className="data"><thead><tr><th></th><th>Strategy</th><th>Buy &amp; hold</th></tr></thead><tbody>
                {METRIC_ROWS.map(([k, l, f]) => <tr key={k}><td>{l}</td><td className={`num ${f === "pct" ? toneClass(res.metrics[k]) : ""}`}>{showMetric(res.metrics[k], f)}</td>
                  <td className="num text-ink-300">{showMetric(res.benchmark.metrics[k], f)}</td></tr>)}
              </tbody></table>
              <div className="grid grid-cols-2 gap-2 mt-3"><Stat label="Final equity" value={fmt.num(res.metrics.final_equity, 0)} tone={tone(res.metrics.total_return)} /><Stat label="Fees paid" value={fmt.num(res.fees_paid)} /></div>
              <div className="text-[10px] text-ink-500 mt-2">{Object.entries(res.assumptions).map(([k, v]) => `${k}: ${v}`).join(" · ")}</div>
            </Card>
          </div>
          <Card title={`Trades · ${res.trades.length}`} right={res.trades.length > 0 && <button className="btn-ghost text-[11px] py-0.5" onClick={() => downloadCsv(`backtest-${res.symbol}-${res.strategy}.csv`, res.trades)}>CSV</button>}>
            {res.trades.length ? <div className="max-h-72 overflow-y-auto"><table className="data"><thead><tr><th>Entry</th><th>Price</th><th>Exit</th><th>Price</th><th>Qty</th><th>P/L</th><th>Return</th></tr></thead><tbody>
              {res.trades.map((t, i) => <tr key={i}><td>{t.entry_date}</td><td className="num">{fmt.num(t.entry_price)}</td><td>{t.exit_date}</td><td className="num">{fmt.num(t.exit_price)}</td>
                <td className="num">{t.quantity}</td><td className={`num ${toneClass(t.pnl)}`}>{fmt.num(t.pnl)}</td><td className={`num ${toneClass(t.return_pct)}`}>{t.return_pct.toFixed(2)}%</td></tr>)}
            </tbody></table></div> : <Empty>No closed trades.</Empty>}
          </Card>
        </>
      ) : <Empty>Configure and run a backtest.</Empty>}
    </div>
  );
}

export default function Backtest() {
  const [mode, setMode] = useState<"single" | "portfolio">("single");
  return (
    <div className="space-y-3">
      <div className="flex rounded border border-ink-700 overflow-hidden w-fit">
        {([["single", "Single stock"], ["portfolio", "Portfolio (multi-stock)"]] as const).map(([k, l]) => (
          <button key={k} onClick={() => setMode(k)} className={`px-3 py-1 text-xs ${mode === k ? "bg-accent text-white" : "text-ink-300 hover:bg-ink-800"}`}>{l}</button>
        ))}
      </div>
      {mode === "single" ? <SingleBacktest /> : <PortfolioBacktest />}
    </div>
  );
}
