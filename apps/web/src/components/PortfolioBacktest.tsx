import { useMemo, useState } from "react";
import { api, downloadCsv, fmt, type Instrument } from "../api";
import { Card, Empty, ErrorBox, Stat, tone, toneClass, useAsync, useMarket } from "./ui";
import { EquityChart } from "./Charts";
import { METRIC_ROWS, showMetric } from "../pages/Backtest";

interface Result {
  strategy: string; symbols: string[]; metrics: Record<string, number | null>; benchmark: { name: string; metrics: Record<string, number | null> };
  fees_paid: number; disclaimer: string; period: { start: string; end: string }; assumptions: Record<string, unknown>;
  equity_curve: { date: string; equity: number }[]; benchmark_curve: { date: string; equity: number }[];
  trades: { symbol: string; entry_date: string; entry_price: number; exit_date: string; exit_price: number; quantity: number; pnl: number; return_pct: number }[];
  skipped?: string[];
  open_positions: { symbol: string; quantity: number; entry_date: string; unrealized_pnl: number }[];
}

export function PortfolioBacktest() {
  const { market } = useMarket();
  const inst = useAsync(() => api.get<Instrument[]>(`/instruments?market=${market}`), [market]);
  const strategies = useAsync(() => api.get<Record<string, { params: Record<string, number> }>>("/backtest/strategies"), []);
  const stocks = (inst.data ?? []).filter((i) => !i.is_index);
  const [picked, setPicked] = useState<string[]>([]);
  const [strategy, setStrategy] = useState("sma_crossover");
  const [f, setF] = useState({ initial_capital: "1000000", sizing: "equal", max_positions: "5", risk_fraction: "0.01", max_position_fraction: "0.2", slippage_bps: "5" });
  const [res, setRes] = useState<Result>();
  const [err, setErr] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const toggle = (s: string) => setPicked(picked.includes(s) ? picked.filter((x) => x !== s) : [...picked, s]);

  async function run() {
    setBusy(true); setErr(undefined);
    try {
      setRes(await api.post<Result>("/backtest/portfolio", {
        market, symbols: picked, strategy, initial_capital: Number(f.initial_capital), sizing: f.sizing,
        max_positions: Number(f.max_positions), risk_fraction: Number(f.risk_fraction),
        max_position_fraction: Number(f.max_position_fraction), slippage_bps: Number(f.slippage_bps),
      }));
    } catch (x) { setErr(x); } finally { setBusy(false); }
  }
  const series = useMemo(() => (res ? [
    { name: "Portfolio", color: "#3b82f6", points: res.equity_curve },
    { name: "Equal-weight B&H", color: "#9aa5b5", points: res.benchmark_curve },
  ] : []), [res]);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  return (
    <div className="space-y-3">
      <Card title={`Portfolio backtest · ${market}`}>
        <div className="text-[11px] text-ink-500 mb-1">Symbols (none selected = all stocks in this market, max 50)</div>
        <div className="flex flex-wrap gap-1 mb-3">
          {stocks.map((s) => <button key={s.symbol} onClick={() => toggle(s.symbol)}
            className={`px-2 py-0.5 rounded border text-xs ${picked.includes(s.symbol) ? "bg-accent border-accent text-white" : "border-ink-700 text-ink-300"}`}>{s.symbol}</button>)}
        </div>
        <div className="grid gap-2 grid-cols-2 md:grid-cols-4 xl:grid-cols-8 items-end">
          <label className="field">Strategy<select className="input" value={strategy} onChange={(e) => setStrategy(e.target.value)}>
            {Object.keys(strategies.data ?? {}).filter((s) => s !== "buy_and_hold").map((s) => <option key={s}>{s}</option>)}</select></label>
          <label className="field">Capital<input className="input" type="number" value={f.initial_capital} onChange={set("initial_capital")} /></label>
          <label className="field">Sizing<select className="input" value={f.sizing} onChange={set("sizing")}><option value="equal">Equal weight</option><option value="risk">Risk-based (ATR stop)</option></select></label>
          <label className="field">Max positions<input className="input" type="number" value={f.max_positions} onChange={set("max_positions")} /></label>
          {f.sizing === "risk" && <label className="field">Risk / trade<input className="input" type="number" step="0.001" value={f.risk_fraction} onChange={set("risk_fraction")} /></label>}
          {f.sizing === "risk" && <label className="field">Max position<input className="input" type="number" step="0.05" value={f.max_position_fraction} onChange={set("max_position_fraction")} /></label>}
          <label className="field">Slippage bps<input className="input" type="number" value={f.slippage_bps} onChange={set("slippage_bps")} /></label>
          <button className="btn h-7" disabled={busy || !stocks.length} onClick={run}>{busy ? "Running…" : "Run"}</button>
        </div>
      </Card>
      <ErrorBox error={err} />
      {res ? (
        <>
          <div className="border border-warn/40 bg-warn/10 text-amber-200 rounded px-3 py-2 text-xs">{res.disclaimer}</div>
          {!!res.skipped?.length && <div role="status" className="border border-warn/40 bg-warn/10 text-amber-200 rounded px-3 py-2 text-xs">
            Left out because of data problems: {res.skipped.join(" | ")}</div>}
          <div className="grid gap-3 xl:grid-cols-3">
            <Card title={`Equity · ${res.symbols.length} symbols · ${res.period.start} → ${res.period.end}`} className="xl:col-span-2"><EquityChart series={series} /></Card>
            <Card title="Metrics vs benchmark">
              <table className="data"><thead><tr><th></th><th>Portfolio</th><th>EW B&amp;H</th></tr></thead><tbody>
                {METRIC_ROWS.map(([k, l, t]) => <tr key={k}><td>{l}</td><td className={`num ${t === "pct" ? toneClass(res.metrics[k]) : ""}`}>{showMetric(res.metrics[k], t)}</td>
                  <td className="num text-ink-300">{showMetric(res.benchmark.metrics[k], t)}</td></tr>)}
              </tbody></table>
              <div className="grid grid-cols-3 gap-2 mt-3">
                <Stat label="Final equity" value={fmt.num(res.metrics.final_equity, 0)} tone={tone(res.metrics.total_return)} />
                <Stat label="Avg positions" value={res.metrics.avg_positions} /><Stat label="Fees" value={fmt.num(res.fees_paid, 0)} />
              </div>
            </Card>
          </div>
          <Card title={`Closed trades · ${res.trades.length} · open positions · ${res.open_positions.length}`}
            right={res.trades.length > 0 && <button className="btn-ghost text-[11px] py-0.5" onClick={() => downloadCsv(`portfolio-backtest-${res.strategy}.csv`, res.trades)}>CSV</button>}>
            {res.trades.length ? <div className="max-h-72 overflow-y-auto"><table className="data"><thead><tr><th>Symbol</th><th>Entry</th><th>Price</th><th>Exit</th><th>Price</th><th>Qty</th><th>P/L</th><th>Return</th></tr></thead><tbody>
              {res.trades.map((t, i) => <tr key={i}><td>{t.symbol}</td><td>{t.entry_date}</td><td className="num">{fmt.num(t.entry_price)}</td><td>{t.exit_date}</td><td className="num">{fmt.num(t.exit_price)}</td>
                <td className="num">{t.quantity}</td><td className={`num ${toneClass(t.pnl)}`}>{fmt.num(t.pnl)}</td><td className={`num ${toneClass(t.return_pct)}`}>{t.return_pct.toFixed(2)}%</td></tr>)}
            </tbody></table></div> : <Empty>No closed trades.</Empty>}
          </Card>
        </>
      ) : <Empty>Choose symbols and run.</Empty>}
    </div>
  );
}
