import { Link } from "react-router-dom";
import { api, fmt, type Signal, type Snapshot } from "../api";
import { ActionBadge, Card, Empty, ErrorBox, Stat, StatusBadge, tone, toneClass, useAsync, useMarket } from "../components/ui";

interface MarketInfo {
  market: string; name: string; is_open: boolean; is_trading_day: boolean; local_time: string; note: string | null;
  currency: string; instrument_count: number;
  indices: { name: string; status: string; snapshot: Snapshot | null }[];
}
interface Account { id: number; name: string; market: string; currency: string; equity: number; total_return: number; unrealized_pnl: number; realized_pnl: number }
interface Portfolio { totals_by_currency: Record<string, { market_value: number | null; unrealized_pnl: number | null; unrealized_pct: number | null; cost: number }> }

function perf(s: Snapshot | null | undefined, days: number) {
  return days === 20 ? s?.roc20 : s?.roc60;
}

export default function Overview() {
  const { market } = useMarket();
  const markets = useAsync(() => api.get<MarketInfo[]>("/markets"), []);
  const scan = useAsync(() => api.post<Snapshot[]>("/scanner", { market }), [market]);
  const signals = useAsync(() => api.get<Signal[]>(`/signals?market=${market}`), [market]);
  const accounts = useAsync(() => api.get<Account[]>("/paper/accounts"), []);
  const portfolio = useAsync(() => api.get<Portfolio>("/portfolio"), []);
  const watch = useAsync(() => api.get<{ id: number; symbol: string; snapshot: Snapshot | null }[]>("/watchlist"), []);

  const rows = scan.data ?? [];
  const byChange = [...rows].filter((r) => r.change_pct != null).sort((a, b) => b.change_pct! - a.change_pct!);
  const gainers = byChange.filter((r) => r.change_pct! > 0).slice(0, 5);
  const losers = byChange.filter((r) => r.change_pct! < 0).reverse().slice(0, 5);
  const active = (signals.data ?? []).filter((s) => s.action === "BUY" || s.action === "SELL");
  const up = rows.filter((r) => r.trend === "up").length;
  const down = rows.filter((r) => r.trend === "down").length;
  const breadth = rows.length ? (up - down) / rows.length : null;
  const anySimulated = rows.some((r) => r.data_status === "simulated");
  const acct = (accounts.data ?? []).find((a) => a.market === market);

  return (
    <div className="space-y-3">
      {anySimulated && (
        <div className="edit-only border border-warn/40 bg-warn/10 text-amber-200 rounded px-3 py-2 text-xs">
          Showing <b>SIMULATED</b> demo data (symbols prefixed DEMO-). These are not real prices.<span className="owner-only"> Import real CSV data on the Markets page.</span>
        </div>
      )}
      <ErrorBox error={markets.error || scan.error} />
      <div className="grid gap-3 grid-cols-1 md:grid-cols-3">
        {(markets.data ?? []).map((m) => (
          <Card key={m.market} title={`${m.name} · ${m.currency}`}
            right={<span className={`text-[11px] ${m.is_open ? "text-up" : "text-ink-500"}`}>{m.is_open ? "● OPEN" : "○ CLOSED"}</span>}>
            <div className="text-[11px] text-ink-500 mb-2">{m.local_time.replace("T", " ")} local · {m.instrument_count} instruments</div>
            {m.indices.map((ix) => (
              <div key={ix.name} className="flex items-center justify-between py-0.5">
                <span>{ix.name}</span>
                {ix.snapshot ? (
                  <span className="num">{fmt.num(ix.snapshot.close)} <span className={toneClass(ix.snapshot.change_pct)}>{fmt.pct(ix.snapshot.change_pct)}</span> <StatusBadge status={ix.snapshot.data_status} /></span>
                ) : <span className="text-ink-500 text-[11px]">no data source<span className="owner-only"> · import CSV</span></span>}
              </div>
            ))}
            {m.note && <div className="text-[10px] text-ink-500 mt-1">{m.note}</div>}
          </Card>
        ))}
      </div>

      <div className="grid gap-3 grid-cols-1 sm:grid-cols-2 xl:grid-cols-4">
        <Card title="Paper portfolio">
          {acct ? (
            <div className="grid grid-cols-2 gap-2">
              <Stat label="Equity" value={`${acct.currency} ${fmt.num(acct.equity, 0)}`} />
              <Stat label="Total return" value={fmt.pct(acct.total_return)} tone={tone(acct.total_return)} />
              <Stat label="Unrealised" value={fmt.num(acct.unrealized_pnl, 0)} tone={tone(acct.unrealized_pnl)} />
              <Stat label="Realised" value={fmt.num(acct.realized_pnl, 0)} tone={tone(acct.realized_pnl)} />
            </div>
          ) : <Empty>No paper account for this market. <Link className="text-accent" to="/paper">Create one</Link></Empty>}
        </Card>
        <Card title="Tracked holdings">
          {portfolio.data && Object.keys(portfolio.data.totals_by_currency).length ? (
            Object.entries(portfolio.data.totals_by_currency).map(([c, t]) => (
              <div key={c} className="grid grid-cols-2 gap-2 mb-1">
                <Stat label={`Value ${c}`} value={fmt.num(t.market_value, 0)} />
                <Stat label="Unrealised" value={fmt.pct(t.unrealized_pct)} tone={tone(t.unrealized_pnl)} />
              </div>
            ))
          ) : <Empty>No holdings. <Link className="text-accent" to="/portfolio">Add holdings</Link></Empty>}
        </Card>
        <Card title="Market breadth (trend)">
          <div className="flex flex-wrap justify-between gap-x-3 gap-y-2">
            <Stat label="Uptrend" value={up} tone="up" />
            <Stat label="Downtrend" value={down} tone="down" />
            <Stat label="Breadth" value={fmt.pct(breadth, 0)} tone={tone(breadth)} />
          </div>
          <div className="text-[10px] text-ink-500 mt-2">Computed from stored instruments only; not a news-sentiment measure.</div>
        </Card>
        <Card title="Performance (median of universe)">
          <div className="grid grid-cols-2 gap-2">
            {[["~1 month (20d)", 20], ["~3 months (60d)", 60]].map(([l, d]) => {
              const v = rows.map((r) => perf(r, d as number)).filter((x): x is number => x != null).sort((a, b) => a - b);
              const med = v.length ? v[Math.floor(v.length / 2)] : null;
              return <Stat key={l} label={l as string} value={fmt.pct(med)} tone={tone(med)} />;
            })}
          </div>
        </Card>
      </div>

      <div className="grid gap-3 grid-cols-1 lg:grid-cols-3">
        <Card title={`Active signals · ${active.length}`} right={<Link to="/signals" className="text-accent text-[11px]">All →</Link>}>
          {active.length ? (
            <table className="data"><tbody>
              {active.slice(0, 8).map((s) => (
                <tr key={s.symbol}><td>{s.symbol}</td><td><ActionBadge action={s.action} /></td>
                  <td className="num text-right">{s.model_confidence?.toFixed(0)}</td><td><StatusBadge status={s.provenance?.data_status} /></td></tr>
              ))}
            </tbody></table>
          ) : <Empty>No BUY/SELL signals meet the thresholds.</Empty>}
        </Card>
        <Card title="Top gainers (last bar)">
          <MoverTable rows={gainers} />
        </Card>
        <Card title="Top losers (last bar)">
          <MoverTable rows={losers} />
        </Card>
      </div>

      <Card title="Watchlist" right={<Link to="/watchlist" className="text-accent text-[11px]">Manage →</Link>}>
        {watch.data?.length ? (
          <table className="data"><thead><tr><th>Symbol</th><th>Close</th><th>Chg</th><th>RSI</th><th>Trend</th><th>Data</th></tr></thead><tbody>
            {watch.data.map((w) => (
              <tr key={w.id}><td>{w.symbol}</td><td className="num">{fmt.num(w.snapshot?.close)}</td>
                <td className={`num ${toneClass(w.snapshot?.change_pct)}`}>{fmt.pct(w.snapshot?.change_pct)}</td>
                <td className="num">{fmt.num(w.snapshot?.rsi14, 1)}</td><td>{w.snapshot?.trend}</td>
                <td><StatusBadge status={w.snapshot?.data_status} /></td></tr>
            ))}
          </tbody></table>
        ) : <Empty>Watchlist is empty.</Empty>}
      </Card>
    </div>
  );
}

function MoverTable({ rows }: { rows: Snapshot[] }) {
  if (!rows.length) return <Empty>No data.</Empty>;
  return (
    <table className="data"><tbody>
      {rows.map((r) => (
        <tr key={r.symbol}><td>{r.symbol}</td><td className="num text-right">{fmt.num(r.close)}</td>
          <td className={`num text-right ${toneClass(r.change_pct)}`}>{fmt.pct(r.change_pct)}</td><td><StatusBadge status={r.data_status} /></td></tr>
      ))}
    </tbody></table>
  );
}
