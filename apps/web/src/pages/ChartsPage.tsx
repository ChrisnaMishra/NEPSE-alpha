import { useState } from "react";
import { api, type Bar } from "../api";
import { Card, Empty, ErrorBox, StatusBadge, useAsync } from "../components/ui";
import { SymbolPicker } from "../components/SymbolPicker";
import { PriceChart } from "../components/Charts";
import { useMarket } from "../components/ui";

export default function ChartsPage() {
  const { market } = useMarket();
  const [sym, setSym] = useState("");
  const data = useAsync(() => (sym ? api.get<{ bars: Bar[]; provenance: { source: string; data_status: string; as_of: string } }>(`/prices/${market}/${sym}`) : Promise.resolve(undefined)), [market, sym]);
  return (
    <div className="space-y-3">
      <Card title="Chart" right={data.data && <span className="text-[11px] text-ink-500">source {data.data.provenance.source} · as of {data.data.provenance.as_of} <StatusBadge status={data.data.provenance.data_status} /></span>}>
        <div className="flex gap-3 items-center mb-2"><SymbolPicker value={sym} onChange={setSym} />
          <span className="text-[11px]"><span className="text-accent">SMA20</span> · <span className="text-warn">SMA50</span> · <span className="text-purple-400">SMA200</span></span></div>
        <ErrorBox error={data.error} />
        {data.data ? <PriceChart bars={data.data.bars} /> : <Empty>Choose a symbol.</Empty>}
      </Card>
    </div>
  );
}
