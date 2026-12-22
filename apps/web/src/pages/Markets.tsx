import { useState, type FormEvent } from "react";
import { api, type Instrument } from "../api";
import { Card, ErrorBox, useAsync, useMarket } from "../components/ui";
import { BulkImport, CorporateActions, FundamentalsImport, HolidayCalendar } from "../components/DataTools";

interface Provider { market: string; provider: string; configured: boolean; note: string }
const INDEX_NAMES: Record<string, string[]> = { NP: ["NEPSE"], IN: ["NIFTY 50", "SENSEX"], US: ["S&P 500", "NASDAQ Composite"] };

export default function Markets() {
  const { market } = useMarket();
  const providers = useAsync(() => api.get<Provider[]>("/providers"), []);
  const inst = useAsync(() => api.get<Instrument[]>(`/instruments?market=${market}`), [market]);
  const [result, setResult] = useState<string>();
  const [err, setErr] = useState<unknown>();
  const [isIndex, setIsIndex] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    form.set("market", market);
    form.set("is_index", String(isIndex));
    if (isIndex) form.set("symbol", String(form.get("name")).replace(/[^A-Za-z0-9]/g, "").toUpperCase() || "INDEX");
    setBusy(true); setErr(undefined); setResult(undefined);
    try {
      const r = await api.upload<{ symbol: string; inserted: number; updated: number; quality: { status: string; issues: string[]; warnings: string[] } }>("/import/csv", form);
      setResult(`${r.symbol}: ${r.inserted} new bars, ${r.updated} updated. Quality: ${r.quality.status.toUpperCase()} ${[...r.quality.issues, ...r.quality.warnings].join("; ")}`);
      inst.reload();
    } catch (x) { setErr(x); } finally { setBusy(false); }
  }

  return (
    <div className="grid gap-3 grid-cols-1 lg:grid-cols-2">
      <Card title="Data providers">
        <table className="data"><thead><tr><th>Market</th><th>Provider</th><th>Status</th><th>Note</th></tr></thead><tbody>
          {(providers.data ?? []).map((p, i) => (
            <tr key={i}><td>{p.market}</td><td>{p.provider}</td>
              <td className={p.configured ? "text-up" : "text-warn"}>{p.configured ? "ready" : "not configured"}</td>
              <td className="whitespace-normal! text-ink-300">{p.note}</td></tr>
          ))}
        </tbody></table>
      </Card>
      <Card className="edit-only owner-only" title={`Import CSV · ${market}`}>
        <form onSubmit={submit} className="grid gap-2">
          <div className="flex gap-2 text-xs">
            <label className="flex items-center gap-1"><input type="radio" checked={!isIndex} onChange={() => setIsIndex(false)} /> Stock</label>
            <label className="flex items-center gap-1"><input type="radio" checked={isIndex} onChange={() => setIsIndex(true)} /> Index</label>
          </div>
          <div className="grid grid-cols-2 gap-2">
            {isIndex ? (
              <label className="field">Index<select name="name" className="input">{INDEX_NAMES[market].map((n) => <option key={n}>{n}</option>)}</select></label>
            ) : (
              <>
                <label className="field">Symbol<input name="symbol" required pattern="[A-Za-z0-9\-\.&_]{1,32}" className="input" /></label>
                <label className="field">Company name<input name="name" className="input" /></label>
                <label className="field">Sector<input name="sector" className="input" /></label>
              </>
            )}
            <label className="field">CSV file<input name="file" type="file" accept=".csv,text/csv" required className="input" /></label>
          </div>
          <p className="text-[11px] text-ink-500">Required columns: date, open, high, low, close (volume optional). Re-importing updates existing dates without duplicates.</p>
          <div><button className="btn" disabled={busy}>{busy ? "Importing…" : "Import"}</button></div>
          {result && <div className="text-xs text-up">{result}</div>}
          <ErrorBox error={err} />
        </form>
      </Card>
      <BulkImport onDone={inst.reload} />
      <FundamentalsImport />
      <HolidayCalendar />
      <CorporateActions />
      <Card title={`Instruments · ${market}`} className="lg:col-span-2">
        <table className="data"><thead><tr><th>Symbol</th><th>Name</th><th>Sector</th><th>Type</th></tr></thead><tbody>
          {(inst.data ?? []).map((i) => <tr key={i.id}><td>{i.symbol}</td><td>{i.name}</td><td>{i.sector ?? "—"}</td><td>{i.is_index ? "Index" : "Stock"}</td></tr>)}
        </tbody></table>
      </Card>
    </div>
  );
}
