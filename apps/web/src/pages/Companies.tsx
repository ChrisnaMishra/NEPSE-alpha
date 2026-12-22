import { useMemo, useState } from "react";
import { api } from "../api";
import { Card, Empty, ErrorBox, useAsync } from "../components/ui";

interface Company { symbol: string; name: string; sector: string; has_prices: boolean; watched: boolean }

export default function Companies() {
  const list = useAsync(() => api.get<{ checked_on: string; companies: Company[] }>("/companies"), []);
  const [text, setText] = useState("");
  const [sector, setSector] = useState("");
  const [added, setAdded] = useState<string[]>([]);
  const [err, setErr] = useState<unknown>();
  const all = useMemo(() => list.data?.companies ?? [], [list.data]);
  const sectors = useMemo(() => {
    const n = new Map<string, number>();
    all.forEach((c) => n.set(c.sector, (n.get(c.sector) ?? 0) + 1));
    return [...n].sort((a, b) => a[0].localeCompare(b[0]));
  }, [all]);
  const q = text.trim().toLowerCase();
  const shown = all.filter((c) => (!sector || c.sector === sector) && (!q || c.symbol.toLowerCase().includes(q) || c.name.toLowerCase().includes(q)))
    .sort((a, b) => Number(b.symbol.toLowerCase() === q) - Number(a.symbol.toLowerCase() === q));
  const funds = all.filter((c) => c.sector === "Mutual Fund").length;
  async function watch(symbol: string) {
    setErr(undefined);
    try { await api.post("/watchlist", { market: "NP", symbol, note: "" }); setAdded((a) => [...a, symbol]); } catch (x) { setErr(x); }
  }
  return (
    <Card title="NEPSE companies">
      <div className="flex flex-col sm:flex-row gap-2">
        <input className="input sm:flex-1" type="search" aria-label="Search companies" placeholder="Search by name or symbol" value={text} onChange={(e) => setText(e.target.value)} />
        <select className="input" aria-label="Sector" value={sector} onChange={(e) => setSector(e.target.value)}>
          <option value="">All sectors</option>{sectors.map(([s, n]) => <option key={s} value={s}>{s} ({n})</option>)}
        </select>
      </div>
      {list.data && <p role="status" className="my-2 text-xs text-ink-300">{shown.length === all.length ? `${all.length - funds} companies and ${funds} mutual funds` : `${shown.length} of ${all.length}`}. List checked on {list.data.checked_on}.</p>}
      <ErrorBox error={err ?? list.error} />
      {shown.length ? <table className="data"><thead><tr><th>Symbol</th><th>Name</th><th>Sector</th><th>Prices</th><th className="edit-only"></th></tr></thead><tbody>
        {shown.map((c) => <tr key={c.symbol}><td className="font-semibold">{c.symbol}</td><td className="whitespace-normal! min-w-44">{c.name}</td><td>{c.sector}</td>
          <td className={c.has_prices ? "text-up" : "text-ink-500"}>{c.has_prices ? "In the app" : "Not yet"}</td>
          <td className="edit-only">{c.watched || added.includes(c.symbol) ? <span className="text-ink-300">Watching</span> : <button className="btn-ghost text-[11px] py-0" aria-label={`Watch ${c.symbol}`} onClick={() => watch(c.symbol)}>Watch</button>}</td></tr>)}
      </tbody></table> : list.data && <Empty>No company matches.</Empty>}
    </Card>
  );
}
