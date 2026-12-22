import { useState } from "react";
import { api, fmt, type Snapshot } from "../api";
import { Card, Empty, ErrorBox, StatusBadge, toneClass, useAsync, useMarket } from "../components/ui";

const NUM_FIELDS: [string, string][] = [
  ["min_price", "Min price"], ["max_price", "Max price"], ["min_change", "Min day chg (0.01=1%)"], ["min_volume", "Min volume"],
  ["min_rsi", "Min RSI"], ["max_rsi", "Max RSI"], ["max_volatility", "Max ann. vol (0.3=30%)"], ["min_rs", "Min 20d return"],
  ["max_pe", "Max P/E"], ["min_market_cap", "Min market cap"], ["min_rs_index", "Min RS vs index (60d)"],
];

export default function Scanner() {
  const { market } = useMarket();
  const [f, setF] = useState<Record<string, string>>({});
  const [q, setQ] = useState<Record<string, unknown>>({});
  const res = useAsync(() => api.post<Snapshot[]>("/scanner", { market, ...q }), [market, q]);

  function run() {
    const body: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(f)) {
      if (v === "") continue;
      if (k === "trend") body[k] = v;
      else if (k === "watchlist_only" || k === "macd_positive" || k === "above_sma50") body[k] = v === "true";
      else body[k] = Number(v);
    }
    setQ(body);
  }
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  return (
    <div className="space-y-3">
      <Card title="Filters">
        <div className="grid gap-2 grid-cols-2 md:grid-cols-6">
          {NUM_FIELDS.map(([k, l]) => <label key={k} className="field">{l}<input className="input" type="number" step="any" value={f[k] ?? ""} onChange={set(k)} /></label>)}
          <label className="field">Trend<select className="input" value={f.trend ?? ""} onChange={set("trend")}><option value="">Any</option><option>up</option><option>down</option><option>sideways</option></select></label>
          <label className="field">MACD hist<select className="input" value={f.macd_positive ?? ""} onChange={set("macd_positive")}><option value="">Any</option><option value="true">Positive</option><option value="false">Negative</option></select></label>
          <label className="field">vs SMA50<select className="input" value={f.above_sma50 ?? ""} onChange={set("above_sma50")}><option value="">Any</option><option value="true">Above</option><option value="false">Below</option></select></label>
          <label className="field">Universe<select className="input" value={f.watchlist_only ?? ""} onChange={set("watchlist_only")}><option value="">All stocks</option><option value="true">Watchlist only</option></select></label>
        </div>
        <div className="mt-2 flex gap-2"><button className="btn" onClick={run}>Scan</button><button className="btn-ghost" onClick={() => { setF({}); setQ({}); }}>Reset</button></div>
      </Card>
      <ErrorBox error={res.error} />
      <Card title={`Results · ${res.data?.length ?? 0}`}>
        {res.data?.length ? (
          <div className="overflow-x-auto"><table className="data"><thead><tr>
            {["Symbol", "Name", "Sector", "Close", "Chg", "Volume", "Vol x", "RSI", "MACD h", "20d", "60d", "RS vs idx", "Ann vol", "Trend", "P/E", "Data", "As of"].map((h) => <th key={h}>{h}</th>)}
          </tr></thead><tbody>
            {res.data.map((r) => (
              <tr key={r.symbol}>
                <td className="font-semibold">{r.symbol}</td><td className="text-ink-300">{r.name}</td><td>{r.sector ?? "—"}</td>
                <td className="num">{fmt.num(r.close)}</td><td className={`num ${toneClass(r.change_pct)}`}>{fmt.pct(r.change_pct)}</td>
                <td className="num">{fmt.num(r.volume, 0)}</td><td className="num">{fmt.num(r.volume_ratio)}</td>
                <td className="num">{fmt.num(r.rsi14, 1)}</td><td className={`num ${toneClass(r.macd_hist)}`}>{fmt.num(r.macd_hist, 3)}</td>
                <td className={`num ${toneClass(r.roc20)}`}>{fmt.pct(r.roc20, 1)}</td><td className={`num ${toneClass(r.roc60)}`}>{fmt.pct(r.roc60, 1)}</td><td className={`num ${toneClass(r.rs_vs_index)}`}>{fmt.pct(r.rs_vs_index, 1)}</td>
                <td className="num">{fmt.pct(r.volatility, 0)}</td><td>{r.trend}</td><td className="num">{fmt.num(r.pe_ratio, 1)}</td>
                <td><StatusBadge status={r.data_status} /></td><td className="text-ink-500">{r.date}</td>
              </tr>
            ))}
          </tbody></table></div>
        ) : <Empty>{res.loading ? "Scanning…" : "No instruments match."}</Empty>}
      </Card>
    </div>
  );
}
