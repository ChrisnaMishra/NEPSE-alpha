import { useState } from "react";
import { api, fmt, type Signal } from "../api";
import { ActionBadge, Card, Empty, ErrorBox, StatusBadge, useAsync, useMarket } from "../components/ui";

export function SignalDetail({ s }: { s: Signal }) {
  if (s.action === "NO_SIGNAL") return <div className="text-warn text-xs">{s.explanation}</div>;
  return (
    <div className="space-y-2 text-xs">
      <div className="flex items-center gap-2"><ActionBadge action={s.action} /><b>{s.symbol}</b><span className="text-ink-500">{s.company_name}</span>
        <StatusBadge status={s.provenance?.data_status} /><span className="text-ink-500">bar {s.as_of} · generated {s.generated_at}</span></div>
      <div className="grid grid-cols-3 md:grid-cols-6 gap-2 num">
        <div><div className="text-ink-500">{s.action === "SELL" ? "Exit zone" : "Entry zone"}</div>{s.entry_zone?.map((v) => fmt.num(v)).join(" – ")}</div>
        <div><div className="text-ink-500">Stop</div>{fmt.num(s.stop_loss)}</div>
        <div><div className="text-ink-500">Target 1</div>{fmt.num(s.target_1)}</div>
        <div><div className="text-ink-500">Target 2</div>{fmt.num(s.target_2)}</div>
        <div><div className="text-ink-500">R:R</div>{s.risk_reward}</div>
        <div><div className="text-ink-500">{s.confidence_source === "ml_calibrated_probability" ? "ML probability" : "Confidence*"}</div>{s.model_confidence}</div>
      </div>
      <div className="grid grid-cols-5 gap-2 num">
        {Object.entries(s.scores ?? {}).map(([k, v]) => <div key={k}><div className="text-ink-500 capitalize">{k}</div>{v ?? "n/a"}</div>)}
      </div>
      <p>{s.explanation}</p>
      {s.evidence && <ul className="list-disc ml-5 text-ink-300">{Object.values(s.evidence).flat().map((e, i) => <li key={i}>{e}</li>)}</ul>}
      {s.invalidation && <div><b className="text-ink-300">Invalidated if:</b> {s.invalidation.join(" · ")}</div>}
      {s.ml_model && <div className={s.ml_model.status === "approved" ? "text-accent" : "text-ink-500"}>
        {s.ml_model.status === "approved"
          ? `ML model #${s.ml_model.model_id} (${s.ml_model.model_type}, out-of-sample AUC ${s.ml_model.oos_auc}): P(up in ${s.ml_model.horizon} bars) = ${((s.ml_model.p_up ?? 0) * 100).toFixed(0)}%. ${s.ml_model.note ?? ""}`
          : `ML: ${s.ml_model.note ?? s.ml_model.status}`}</div>}
      {s.data_quality && <div className="text-ink-500">Data quality: {s.data_quality.status} {[...s.data_quality.issues, ...s.data_quality.warnings].join("; ")}</div>}
      <div className="text-[10px] text-ink-500">*{s.disclaimer}</div>
    </div>
  );
}

export default function Signals() {
  const { market } = useMarket();
  const list = useAsync(() => api.get<Signal[]>(`/signals?market=${market}`), [market]);
  const [sel, setSel] = useState<string>();
  const detail = useAsync(() => (sel ? api.get<Signal>(`/signals/${market}/${sel}`) : Promise.resolve(undefined)), [market, sel]);
  return (
    <div className="space-y-3">
      <ErrorBox error={list.error} />
      <Card title="Signals (rule-based multi-factor engine · no ML model trained yet)">
        {list.data?.length ? (
          <div className="overflow-x-auto"><table className="data"><thead><tr>
            {["Symbol", "Action", "Entry", "Stop", "T1", "T2", "R:R", "Tech", "Trend", "Fund", "Conf*", "Quality", "Data", "Bar"].map((h) => <th key={h}>{h}</th>)}
          </tr></thead><tbody>
            {list.data.map((s) => (
              <tr key={s.symbol} onClick={() => setSel(s.symbol)} className="cursor-pointer">
                <td className="font-semibold">{s.symbol}</td><td><ActionBadge action={s.action} /></td>
                <td className="num">{s.entry_zone?.map((v) => fmt.num(v)).join("–") ?? "—"}</td>
                <td className="num">{fmt.num(s.stop_loss)}</td><td className="num">{fmt.num(s.target_1)}</td><td className="num">{fmt.num(s.target_2)}</td>
                <td className="num">{s.risk_reward ?? "—"}</td><td className="num">{s.scores?.technical ?? "—"}</td><td className="num">{s.scores?.trend ?? "—"}</td>
                <td className="num">{s.scores?.fundamental ?? "n/a"}</td><td className="num">{s.model_confidence ?? "—"}</td>
                <td>{s.data_quality_status}</td><td><StatusBadge status={s.provenance?.data_status} /></td><td className="text-ink-500">{s.as_of ?? "—"}</td>
              </tr>
            ))}
          </tbody></table></div>
        ) : <Empty>No instruments in this market.</Empty>}
        <div className="text-[10px] text-ink-500 mt-2">*Confidence measures factor agreement, not the probability of profit. Click a row for detail.</div>
      </Card>
      {detail.data && <Card title="Signal detail"><SignalDetail s={detail.data} /></Card>}
    </div>
  );
}
