import { api, type Instrument } from "../api";
import { useAsync, useMarket } from "./ui";

export function SymbolPicker({ value, onChange }: { value: string; onChange: (s: string) => void }) {
  const { market } = useMarket();
  const { data } = useAsync(() => api.get<Instrument[]>(`/instruments?market=${market}`), [market]);
  const list = (data ?? []).filter((i) => !i.is_index);
  return (
    <select className="input min-w-56" value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">Select symbol…</option>
      {list.map((i) => <option key={i.id} value={i.symbol}>{i.symbol} — {i.name}</option>)}
    </select>
  );
}
