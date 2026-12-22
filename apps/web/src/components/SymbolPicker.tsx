import { api, type Instrument } from "../api";
import { useAsync, useMarket } from "./ui";

type Choice = Pick<Instrument, "symbol" | "name">;

/** `all` also offers every listed NEPSE company, for places that work without prices. */
export function SymbolPicker({ value, onChange, all }: { value: string; onChange: (s: string) => void; all?: boolean }) {
  const { market } = useMarket();
  const { data } = useAsync(async () => {
    const [known, listed] = await Promise.all([
      api.get<Instrument[]>(`/instruments?market=${market}`),
      all && market === "NP" ? api.get<{ companies: Choice[] }>("/companies").then((r) => r.companies) : [],
    ]);
    const choices = new Map<string, Choice>(listed.map((c) => [c.symbol, c]));
    known.filter((i) => !i.is_index && !choices.has(i.symbol)).forEach((i) => choices.set(i.symbol, i));
    return [...choices.values()].sort((a, b) => a.symbol.localeCompare(b.symbol));
  }, [market, all]);
  return (
    <select className="input min-w-56" value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">Select symbol…</option>
      {(data ?? []).map((i) => <option key={i.symbol} value={i.symbol}>{i.symbol} — {i.name}</option>)}
    </select>
  );
}
