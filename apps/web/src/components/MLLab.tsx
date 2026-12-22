import { useState } from "react";
import { api, fmt } from "../api";
import { Card, Empty, ErrorBox, useAsync, useMarket } from "./ui";

interface Oos { n: number; auc: number | null; brier: number; log_loss: number; accuracy: number }
interface Summary { id: number; market: string; horizon: number; model_type: string; status: string; created_at: string; oos_auc: number | null; oos_brier: number; oos_n: number; rule_auc: number | null; gate_reasons: string[]; data_statuses: string[]; symbols: number }
interface Candidate { oos: Oos; folds: (Oos & { train_end: string; test_start: string; test_end: string; n_train: number })[]; calibration: { bin: string; count: number; mean_predicted: number; observed_up_rate: number }[]; economic_before_costs: Record<string, number | null> }
interface Report { chosen: string; target: string; candidates: Record<string, Candidate>; baselines: Record<string, Oos>; gate: { approved: boolean; reasons: string[]; rules: Record<string, number> }; data_range: { start: string; end: string }; symbols: string[]; data_statuses: string[] }

const STATUS: Record<string, string> = { approved: "bg-up/20 text-up", rejected: "bg-down/20 text-down", retired: "bg-ink-700 text-ink-300" };
const Badge = ({ s }: { s: string }) => <span className={`rounded px-1.5 py-0.5 text-[11px] font-semibold ${STATUS[s] ?? ""}`}>{s.toUpperCase()}</span>;

function OosRow({ name, m, highlight }: { name: string; m: Oos; highlight?: boolean }) {
  return <tr className={highlight ? "text-white font-semibold" : ""}><td>{name}</td><td className="num">{m.n}</td><td className="num">{m.auc ?? "—"}</td>
    <td className="num">{m.brier}</td><td className="num">{m.log_loss}</td><td className="num">{fmt.pct(m.accuracy, 1).replace("+", "")}</td></tr>;
}

function ModelDetail({ id, onChange }: { id: number; onChange: () => void }) {
  const d = useAsync(() => api.get<Summary & { report: Report }>(`/ml/models/${id}`), [id]);
  if (!d.data) return <ErrorBox error={d.error} />;
  const r = d.data.report;
  const best = r.candidates[r.chosen];
  return (
    <div className="space-y-3">
      <Card title={`Model #${id} · ${r.target}`} right={<Badge s={d.data.status} />}>
        <div className="text-xs text-ink-300 mb-2">Data {r.data_range.start} → {r.data_range.end} · {r.symbols.length} symbols · data status: {r.data_statuses.join(", ")}</div>
        {r.gate.approved ? <div className="text-xs text-up mb-2">Passed the promotion gate: used for signal confidence in this market.</div>
          : <ul className="text-xs text-down list-disc ml-5 mb-2">{r.gate.reasons.map((x) => <li key={x}>{x}</li>)}</ul>}
        <table className="data"><thead><tr><th>Out-of-sample</th><th>Rows</th><th>AUC</th><th>Brier</th><th>Log loss</th><th>Accuracy</th></tr></thead><tbody>
          {Object.entries(r.candidates).map(([k, c]) => <OosRow key={k} name={`${k}${k === r.chosen ? " (chosen)" : ""}`} m={c.oos} highlight={k === r.chosen} />)}
          <OosRow name="Baseline: rule engine" m={r.baselines.rule_engine} />
          <OosRow name="Baseline: base rate" m={r.baselines.base_rate} />
        </tbody></table>
        <div className="text-[10px] text-ink-500 mt-2">Gate: AUC ≥ {r.gate.rules.min_auc}, beats rule engine by ≥ {r.gate.rules.min_auc_edge_over_rules}, Brier below base rate, ≥ {r.gate.rules.min_oos_samples} out-of-sample rows, no simulated data. AUC 0.5 = no skill.</div>
        {d.data.status === "approved" && <button className="edit-only owner-only btn-ghost mt-2" onClick={async () => { await api.post(`/ml/models/${id}/retire`, {}); d.reload(); onChange(); }}>Retire model</button>}
      </Card>
      <div className="grid gap-3 lg:grid-cols-2">
        <Card title="Calibration (chosen model, out of sample)">
          <table className="data"><thead><tr><th>Predicted</th><th>Rows</th><th>Mean predicted</th><th>Observed up-rate</th></tr></thead><tbody>
            {best.calibration.map((b) => <tr key={b.bin}><td>{b.bin}</td><td className="num">{b.count}</td><td className="num">{fmt.pct(b.mean_predicted, 1).replace("+", "")}</td><td className="num">{fmt.pct(b.observed_up_rate, 1).replace("+", "")}</td></tr>)}
          </tbody></table>
          <div className="text-[10px] text-ink-500 mt-2">Well calibrated when the two columns are close.</div>
        </Card>
        <Card title="Walk-forward folds (chosen model)">
          <table className="data"><thead><tr><th>Train to</th><th>Test</th><th>Train rows</th><th>Test rows</th><th>AUC</th><th>Brier</th></tr></thead><tbody>
            {best.folds.map((f) => <tr key={f.test_start}><td>{f.train_end}</td><td>{f.test_start} → {f.test_end}</td><td className="num">{f.n_train}</td><td className="num">{f.n}</td><td className="num">{f.auc ?? "—"}</td><td className="num">{f.brier}</td></tr>)}
          </tbody></table>
          <div className="text-[10px] text-ink-500 mt-2">Mean forward return, all OOS rows: {fmt.pct(best.economic_before_costs.mean_fwd_return_all, 3)} · when P ≥ 0.55: {fmt.pct(best.economic_before_costs["mean_fwd_return_when_p_ge_0.55"], 3)} (before costs).</div>
        </Card>
      </div>
    </div>
  );
}

export function MLLab() {
  const { market } = useMarket();
  const models = useAsync(() => api.get<Summary[]>(`/ml/models?market=${market}`), [market]);
  const [horizon, setHorizon] = useState("5");
  const [type, setType] = useState("auto");
  const [sel, setSel] = useState<number>();
  const [err, setErr] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  async function train() {
    setBusy(true); setErr(undefined);
    try { const r = await api.post<Summary>("/ml/train", { market, horizon: Number(horizon), model_type: type }); models.reload(); setSel(r.id); }
    catch (x) { setErr(x); } finally { setBusy(false); }
  }
  return (
    <div className="space-y-3">
      <Card className="edit-only owner-only" title={`Train a model · ${market}`}>
        <div className="flex flex-wrap gap-2 items-end">
          <label className="field">Horizon (bars)<input className="input w-24" type="number" min={1} max={60} value={horizon} onChange={(e) => setHorizon(e.target.value)} /></label>
          <label className="field">Model<select className="input" value={type} onChange={(e) => setType(e.target.value)}>
            <option value="auto">Auto (best out-of-sample AUC)</option><option value="logistic">Logistic regression</option><option value="gradient_boosting">Gradient boosting</option></select></label>
          <button className="btn" disabled={busy} onClick={train}>{busy ? "Training (walk-forward)…" : "Train & evaluate"}</button>
        </div>
        <p className="text-[11px] text-ink-500 mt-2">Predicts whether the price will be higher after the horizon, using all stocks in this market. Evaluated walk-forward with a purge gap; approved only if it beats the rule engine out of sample. Models trained on simulated (DEMO) data are never approved.</p>
        <div className="mt-2"><ErrorBox error={err} /></div>
      </Card>
      <Card title="Models">
        {models.data?.length ? <table className="data"><thead><tr><th>#</th><th>Created</th><th>Model</th><th>Horizon</th><th>Status</th><th>OOS AUC</th><th>Rules AUC</th><th>Brier</th><th>OOS rows</th><th>Data</th></tr></thead><tbody>
          {models.data.map((m) => <tr key={m.id} className="cursor-pointer" onClick={() => setSel(m.id)}><td>{m.id}</td><td className="text-ink-500">{m.created_at.slice(0, 16).replace("T", " ")}</td>
            <td>{m.model_type}</td><td className="num">{m.horizon}</td><td><Badge s={m.status} /></td><td className="num">{m.oos_auc ?? "—"}</td><td className="num">{m.rule_auc ?? "—"}</td>
            <td className="num">{m.oos_brier}</td><td className="num">{m.oos_n}</td><td>{m.data_statuses?.join(", ")}</td></tr>)}
        </tbody></table> : <Empty>No models trained for this market yet.</Empty>}
      </Card>
      {sel && <ModelDetail key={sel} id={sel} onChange={models.reload} />}
    </div>
  );
}
