import { useState } from "react";
import { api, fmt, type Instrument, type Market } from "../api";
import { ActionBadge, Card, Empty, ErrorBox, StatusBadge, useAsync, useMarket } from "../components/ui";

interface Daily {
  market: Market; market_name: string; latest_bar_date: string | null; generated_at: string; instruments: number;
  data_status_counts: Record<string, number>; disclaimer: string;
  indices: { symbol: string; close: number; change_pct: number | null; date: string; data_status: string }[];
  gainers: { symbol: string; close: number; change_pct: number; data_status: string }[];
  losers: { symbol: string; close: number; change_pct: number; data_status: string }[];
  signal_counts: Record<string, number>;
  signals: { symbol: string; action: string; confidence: number | null; confidence_source: string; stop_loss: number | null; target_1: number | null; explanation: string }[];
  alerts: { symbol: string; bar_date: string; message: string; data_status: string }[];
  paper_accounts: { name: string; equity: number; cash: number; total_return: number; realized_pnl: number; unrealized_pnl: number }[];
}
interface Stats { count: number; evaluated: number; pending: number; hit_rate: number | null; avg_ret_5: number | null; avg_ret_20: number | null; target_first: number; stop_first: number }
interface HistRow { id: number; symbol: string; as_of: string; action: string; source: string; close: number; confidence: number | null; confidence_source: string;
  entry_price: number | null; ret_5: number | null; ret_20: number | null; first_hit: string | null; status: string; correct: boolean | null; data_status: string }
interface History { rows: HistRow[]; summary: Record<"recorded" | "backfill", { by_action: Record<string, Stats>; by_confidence: Record<string, Stats> }> & { notes: string[] } }

const pctOrDash = (v: number | null) => (v == null ? "—" : fmt.pct(v));
const rate = (v: number | null) => (v == null ? "—" : `${(v * 100).toFixed(1)}%`);

function DailyReport() {
  const { market } = useMarket();
  const r = useAsync(() => api.get<Daily>(`/reports/daily/${market}`), [market]);
  if (r.error) return <ErrorBox error={r.error} />;
  if (!r.data) return <Empty>Loading…</Empty>;
  const d = r.data;
  const Movers = ({ rows }: { rows: Daily["gainers"] }) => rows.length ? <table className="data"><tbody>
    {rows.map((m) => <tr key={m.symbol}><td>{m.symbol}</td><td className="num">{fmt.num(m.close)}</td><td className={`num ${m.change_pct >= 0 ? "text-up" : "text-down"}`}>{fmt.pct(m.change_pct)}</td><td><StatusBadge status={m.data_status} /></td></tr>)}
  </tbody></table> : <Empty>None.</Empty>;
  return (
    <div className="space-y-3">
      <Card title={`${d.market_name} · latest stored bar ${d.latest_bar_date ?? "—"}`} right={<a className="btn-ghost text-[11px] py-0.5" href={`/api/reports/daily/${market}.html`} target="_blank" rel="noopener">Printable / PDF</a>}>
        <div className="text-xs text-ink-300">{d.instruments} stocks · data: {Object.entries(d.data_status_counts).map(([k, v]) => `${k} ${v}`).join(", ") || "none"} · signals: {Object.entries(d.signal_counts).map(([k, v]) => `${k} ${v}`).join(", ") || "none"}</div>
        <div className="text-[11px] text-amber-200 mt-1">{d.disclaimer}</div>
        <div className="text-[10px] text-ink-500 mt-1">For a PDF, open the printable version and use your browser's Print → Save as PDF.</div>
      </Card>
      <div className="grid gap-3 md:grid-cols-3">
        <Card title="Indices">{d.indices.length ? <table className="data"><tbody>{d.indices.map((i) => <tr key={i.symbol}><td>{i.symbol}</td><td className="num">{fmt.num(i.close)}</td><td className="num">{pctOrDash(i.change_pct)}</td></tr>)}</tbody></table> : <Empty>No index data imported.</Empty>}</Card>
        <Card title="Top gainers"><Movers rows={d.gainers} /></Card>
        <Card title="Top losers"><Movers rows={d.losers} /></Card>
      </div>
      <Card title="BUY / SELL signals">
        {d.signals.length ? <table className="data"><thead><tr><th>Symbol</th><th>Action</th><th>Confidence</th><th>Stop</th><th>Target 1</th><th>Why</th></tr></thead><tbody>
          {d.signals.map((s) => <tr key={s.symbol}><td>{s.symbol}</td><td><ActionBadge action={s.action} /></td><td className="num">{fmt.num(s.confidence, 1)}{s.confidence_source === "ml_calibrated_probability" ? " (ML)" : ""}</td>
            <td className="num">{fmt.num(s.stop_loss)}</td><td className="num">{fmt.num(s.target_1)}</td><td className="whitespace-normal! text-ink-300 min-w-64">{s.explanation}</td></tr>)}
        </tbody></table> : <Empty>No BUY or SELL signals on the latest data.</Empty>}
      </Card>
      <div className="grid gap-3 md:grid-cols-2">
        <Card title="Recent alerts">{d.alerts.length ? <table className="data"><tbody>{d.alerts.map((a, i) => <tr key={i}><td>{a.bar_date}</td><td className="whitespace-normal!">{a.message}</td></tr>)}</tbody></table> : <Empty>None.</Empty>}</Card>
        <Card title="Paper accounts (simulated)">{d.paper_accounts.length ? <table className="data"><thead><tr><th>Account</th><th>Equity</th><th>Return</th></tr></thead><tbody>
          {d.paper_accounts.map((a) => <tr key={a.name}><td>{a.name}</td><td className="num">{fmt.num(a.equity)}</td><td className="num">{fmt.pct(a.total_return)}</td></tr>)}</tbody></table> : <Empty>No paper accounts in this market.</Empty>}</Card>
      </div>
    </div>
  );
}

function StatsTable({ rows }: { rows: Record<string, Stats> }) {
  const entries = Object.entries(rows).filter(([, v]) => v.count);
  if (!entries.length) return <Empty>No signals.</Empty>;
  return <table className="data"><thead><tr><th></th><th>Signals</th><th>Evaluated</th><th>Hit rate</th><th>Avg 5-bar</th><th>Avg 20-bar</th><th>Target first</th><th>Stop first</th></tr></thead><tbody>
    {entries.map(([k, v]) => <tr key={k}><td>{k}</td><td className="num">{v.count}</td><td className="num">{v.evaluated}</td><td className="num">{rate(v.hit_rate)}</td>
      <td className="num">{pctOrDash(v.avg_ret_5)}</td><td className="num">{pctOrDash(v.avg_ret_20)}</td><td className="num">{v.target_first}</td><td className="num">{v.stop_first}</td></tr>)}
  </tbody></table>;
}

function TrackRecord() {
  const { market } = useMarket();
  const [source, setSource] = useState<"recorded" | "backfill">("recorded");
  const h = useAsync(() => api.get<History>(`/history/signals?market=${market}&limit=2000`), [market]);
  const [busy, setBusy] = useState(""); const [err, setErr] = useState<unknown>(); const [msg, setMsg] = useState("");
  async function run(kind: "record" | "backfill") {
    setBusy(kind); setErr(undefined); setMsg("");
    try {
      if (kind === "record") {
        const r = await api.post<Record<string, number>>("/history/record", { market });
        setMsg(Object.entries(r).map(([k, v]) => `${k} ${v}`).join(", "));
      } else {
        // One stock per request: each takes a few seconds (a full signal per past bar), so show progress.
        const stocks = (await api.get<Instrument[]>(`/instruments?market=${market}`)).filter((i) => !i.is_index);
        const total = { created: 0, updated: 0, kept: 0 };
        for (const [n, inst] of stocks.entries()) {
          setMsg(`Backfilling ${inst.symbol} (${n + 1}/${stocks.length})…`);
          const r = await api.post<typeof total>("/history/backfill", { market, symbols: [inst.symbol], bars: 250 });
          total.created += r.created; total.updated += r.updated; total.kept += r.kept;
        }
        setMsg(`Backfilled ${stocks.length} stocks: created ${total.created}, updated ${total.updated}, kept recorded ${total.kept}`);
      }
      h.reload();
    } catch (x) { setErr(x); } finally { setBusy(""); }
  }
  const rows = (h.data?.rows ?? []).filter((r) => r.source === source);
  const s = h.data?.summary[source];
  return (
    <div className="space-y-3">
      <Card title={`Signal track record · ${market}`} right={<a className="btn-ghost text-[11px] py-0.5" href={`/api/export/signal-history.csv?market=${market}`}>CSV</a>}>
        <div className="flex flex-wrap gap-2 items-center">
          <button className="edit-only owner-only btn" disabled={!!busy} onClick={() => run("record")}>{busy === "record" ? "Recording…" : "Record today's signals"}</button>
          <button className="edit-only owner-only btn-ghost" disabled={!!busy} onClick={() => run("backfill")}>{busy === "backfill" ? "Backfilling…" : "Backfill last 250 bars"}</button>
          <div className="flex rounded border border-ink-700 overflow-hidden ml-auto">
            {(["recorded", "backfill"] as const).map((k) => <button key={k} onClick={() => setSource(k)} className={`px-3 py-1 text-xs ${source === k ? "bg-accent text-white" : "text-ink-300 hover:bg-ink-800"}`}>{k === "recorded" ? "Recorded" : "Backfilled (hypothetical)"}</button>)}
          </div>
        </div>
        {msg && <div className="text-xs text-ink-300 mt-2">{msg}</div>}
        <div className="mt-2"><ErrorBox error={err} /></div>
        <ul className="text-[11px] text-ink-500 mt-2 list-disc ml-5">{h.data?.summary.notes.map((n) => <li key={n}>{n}</li>)}
          <li>Recorded = saved on the day it was produced. Record once per day (or run scripts/daily_run.py on a schedule) to build an honest track record.</li></ul>
      </Card>
      {s && <div className="grid gap-3 xl:grid-cols-2">
        <Card title="By action"><StatsTable rows={s.by_action} /></Card>
        <Card title="BUY/SELL by confidence"><StatsTable rows={s.by_confidence} />
          <div className="text-[10px] text-ink-500 mt-2">If confidence meant something, higher buckets would show higher hit rates.</div></Card>
      </div>}
      <Card title={`Signals · ${rows.length}`} right={h.loading && <span className="text-[11px] text-ink-500">updating…</span>}>
        {rows.length ? <div className="max-h-[28rem] overflow-y-auto"><table className="data"><thead><tr><th>Date</th><th>Symbol</th><th>Action</th><th>Conf.</th><th>Close</th><th>Entry</th><th>5-bar</th><th>20-bar</th><th>First hit</th><th>Result</th></tr></thead><tbody>
          {rows.map((r) => <tr key={r.id}><td>{r.as_of}</td><td>{r.symbol}</td><td><ActionBadge action={r.action} /></td><td className="num">{fmt.num(r.confidence, 1)}</td><td className="num">{fmt.num(r.close)}</td>
            <td className="num">{fmt.num(r.entry_price)}</td><td className="num">{pctOrDash(r.ret_5)}</td><td className="num">{pctOrDash(r.ret_20)}</td><td>{r.first_hit ?? "—"}</td>
            <td>{r.status === "pending" ? <span className="text-ink-500">pending</span> : r.correct == null ? "—" : r.correct ? <span className="text-up">right</span> : <span className="text-down">wrong</span>}</td></tr>)}
        </tbody></table></div> : <Empty>{source === "recorded" ? "Nothing recorded yet. Click “Record today's signals”." : "No backfilled signals yet."}</Empty>}
      </Card>
    </div>
  );
}

function Exports() {
  const accounts = useAsync(() => api.get<{ id: number; name: string; market: string }[]>("/paper/accounts"), []);
  const link = (href: string, label: string) => <li key={href}><a className="text-accent hover:underline" href={href}>{label}</a></li>;
  return (
    <Card title="CSV exports">
      <ul className="space-y-1 text-sm">
        {link("/api/export/signal-history.csv", "Signal history (all markets, with outcomes)")}
        {link("/api/export/alerts.csv", "Triggered alerts")}
        {link("/api/export/holdings.csv", "Portfolio holdings")}
        {(accounts.data ?? []).map((a) => link(`/api/export/paper-orders.csv?account_id=${a.id}`, `Paper orders: ${a.name} (${a.market})`))}
      </ul>
      <p className="text-[11px] text-ink-500 mt-3">Backtest trades can be downloaded from the Backtesting page after a run. Text cells that start with = + - or @ are prefixed with ' so spreadsheets don't run them as formulas.</p>
    </Card>
  );
}

export default function Reports() {
  const [tab, setTab] = useState<"daily" | "track" | "exports">("daily");
  return (
    <div className="space-y-3">
      <div className="flex rounded border border-ink-700 overflow-hidden w-fit">
        {([["daily", "Daily report"], ["track", "Signal track record"], ["exports", "Exports"]] as const).map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} className={`px-3 py-1 text-xs ${tab === k ? "bg-accent text-white" : "text-ink-300 hover:bg-ink-800"}`}>{l}</button>
        ))}
      </div>
      {tab === "daily" ? <DailyReport /> : tab === "track" ? <TrackRecord /> : <Exports />}
    </div>
  );
}
