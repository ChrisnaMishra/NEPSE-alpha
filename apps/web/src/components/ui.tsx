import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { ApiError, type Market } from "../api";

const STATUS_STYLE: Record<string, string> = {
  live: "bg-green-500/15 text-green-400 border-green-500/40",
  delayed: "bg-sky-500/15 text-sky-300 border-sky-500/40",
  historical: "bg-indigo-500/15 text-indigo-300 border-indigo-500/40",
  imported: "bg-cyan-500/15 text-cyan-300 border-cyan-500/40",
  cached: "bg-slate-500/15 text-slate-300 border-slate-500/40",
  simulated: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  no_data: "bg-ink-800 text-ink-500 border-ink-700",
};

export function StatusBadge({ status }: { status?: string | null }) {
  const s = status ?? "no_data";
  return (
    <span className={`inline-block border rounded px-1.5 text-[10px] uppercase tracking-wide ${STATUS_STYLE[s] ?? STATUS_STYLE.no_data}`}>
      {s.replace("_", " ")}
    </span>
  );
}

export function ActionBadge({ action }: { action: string }) {
  const c = action === "BUY" ? "bg-up/20 text-up" : action === "SELL" ? "bg-down/20 text-down"
    : action === "HOLD" ? "bg-ink-700 text-ink-100" : "bg-ink-800 text-ink-500";
  return <span className={`rounded px-1.5 py-0.5 text-[11px] font-semibold ${c}`}>{action.replace("_", " ")}</span>;
}

export function Card({ title, right, children, className = "" }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`min-w-0 bg-ink-900 border border-ink-800 rounded-md ${className}`}>
      {title && (
        <header className="flex items-center justify-between px-3 py-2 border-b border-ink-800">
          <h2 className="text-[11px] uppercase tracking-wider text-ink-300 font-semibold">{title}</h2>
          {right}
        </header>
      )}
      <div className="p-3 overflow-x-auto">{children}</div>
    </section>
  );
}

export function Stat({ label, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "up" | "down" }) {
  return (
    <div>
      <div className="text-[11px] uppercase tracking-wide text-ink-500">{label}</div>
      <div className={`num text-lg ${tone === "up" ? "text-up" : tone === "down" ? "text-down" : ""}`}>{value}</div>
      {sub && <div className="text-[11px] text-ink-500">{sub}</div>}
    </div>
  );
}

export const tone = (v: number | null | undefined) => (v == null ? undefined : v >= 0 ? ("up" as const) : ("down" as const));
export const toneClass = (v: number | null | undefined) => (v == null ? "" : v >= 0 ? "text-up" : "text-down");

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  const msg = error instanceof ApiError ? `${error.status}: ${error.message}` : String(error);
  return <div className="border border-down/40 bg-down/10 text-red-300 rounded px-3 py-2 text-xs">{msg}</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="text-ink-500 text-xs py-4 text-center">{children}</div>;
}

/** Fetch helper: re-runs when deps change; exposes reload(). */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | undefined>();
  const [error, setError] = useState<unknown>();
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(undefined);
    fn().then((d) => alive && setData(d)).catch((e) => alive && setError(e)).finally(() => alive && setLoading(false));
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, error, loading, reload: () => setTick((t) => t + 1) };
}

const MarketCtx = createContext<{ market: Market; setMarket: (m: Market) => void }>({ market: "NP", setMarket: () => {} });
export const MarketProvider = MarketCtx.Provider;
export const useMarket = () => useContext(MarketCtx);
