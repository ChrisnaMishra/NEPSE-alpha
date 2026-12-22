import { useState } from "react";
import { api } from "../api";
import { Card, ErrorBox } from "./ui";

interface Result { refreshed: { symbol: string; inserted: number; updated: number }[]; failed: { symbol: string; error: string }[]; skipped_over_quota: string[] }

export function AlphaRefresh({ configured }: { configured: boolean }) {
  const [symbols, setSymbols] = useState("");
  const [res, setRes] = useState<Result>();
  const [err, setErr] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  async function run() {
    setBusy(true); setErr(undefined); setRes(undefined);
    try { setRes(await api.post<Result>("/providers/alpha-vantage/refresh", { symbols: symbols.split(/[\s,]+/).filter(Boolean) })); }
    catch (x) { setErr(x); } finally { setBusy(false); }
  }
  return (
    <Card className="edit-only owner-only" title="US end-of-day refresh (Alpha Vantage)">
      {!configured && <p className="text-xs text-warn mb-2">Not configured: add a free ALPHA_VANTAGE_API_KEY to .env and restart the backend.</p>}
      <div className="flex gap-2"><input className="input flex-1" placeholder="IBM, MSFT (max 25)" value={symbols} onChange={(e) => setSymbols(e.target.value)} />
        <button className="btn" disabled={!configured || busy || !symbols.trim()} onClick={run}>{busy ? "Fetching…" : "Refresh"}</button></div>
      <p className="text-[10px] text-ink-500 mt-1">Free tier: about 25 requests per day. Data is stored as "historical".</p>
      {res && <div className="text-xs mt-2">
        {res.refreshed.map((r) => <div key={r.symbol} className="text-up">{r.symbol}: {r.inserted} new, {r.updated} updated</div>)}
        {res.failed.map((r) => <div key={r.symbol} className="text-down">{r.symbol}: {r.error}</div>)}
      </div>}
      <div className="mt-2"><ErrorBox error={err} /></div>
    </Card>
  );
}
