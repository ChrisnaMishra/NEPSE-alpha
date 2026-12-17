import { api } from "../api";
import { Card, ErrorBox, useAsync } from "../components/ui";
import { AlphaRefresh } from "../components/AlphaRefresh";

export default function SettingsPage() {
  const h = useAsync(() => api.get<{ status: string; app: string; real_trading_enabled: boolean }>("/health"), []);
  const r = useAsync(() => api.get<{ status: string; database: string; providers: { market: string; provider: string; configured: boolean; note: string }[] }>("/health/ready"), []);
  return (
    <div className="grid gap-3 md:grid-cols-2">
      <Card title="System health">
        <ErrorBox error={h.error || r.error} />
        <table className="data"><tbody>
          <tr><td>API</td><td className={h.data?.status === "ok" ? "text-up" : "text-down"}>{h.data?.status ?? "unreachable"}</td></tr>
          <tr><td>Database</td><td className={r.data?.database === "ok" ? "text-up" : "text-down"}>{r.data?.database ?? "unknown"}</td></tr>
          <tr><td>Real-money trading</td><td className="text-up">{h.data ? (h.data.real_trading_enabled ? "ENABLED (unexpected!)" : "Disabled (by design)") : "—"}</td></tr>
          <tr><td>LLM provider</td><td>None (local deterministic analysis)</td></tr>
        </tbody></table>
      </Card>
      <Card title="Configuration">
        <p className="text-ink-300 text-xs">Settings are read from the <code>.env</code> file in the project root (copy <code>.env.example</code>). API keys are never shown or stored in the browser.</p>
        <ul className="list-disc ml-5 mt-2 text-xs text-ink-300">
          {(r.data?.providers ?? []).map((p, i) => <li key={i}>{p.market} · {p.provider}: {p.configured ? "ready" : "not configured"}</li>)}
        </ul>
      </Card>
      <AlphaRefresh configured={!!r.data?.providers.find((p) => p.provider === "alpha_vantage")?.configured} />
    </div>
  );
}
