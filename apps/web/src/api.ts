export type Market = "NP" | "IN" | "US";
export const MARKETS: { code: Market; label: string }[] = [
  { code: "NP", label: "Nepal" },
  { code: "IN", label: "India" },
  { code: "US", label: "USA" },
];

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** Fired when any call returns 401 so the app can show the login screen. */
export const AUTH_EVENT = "hub:unauthorized";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("X-Requested-With", "hub"); // CSRF header required by the API for writes
  const res = await fetch(`/api${path}`, { ...init, headers, credentials: "same-origin" });
  if (res.status === 401 && !path.startsWith("/auth/")) window.dispatchEvent(new Event(AUTH_EVENT));
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* ignore non-JSON error bodies */
    }
    throw new ApiError(res.status, detail);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body: unknown) =>
    request<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  patch: <T>(path: string, body: unknown) =>
    request<T>(path, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  del: (path: string) => request<void>(path, { method: "DELETE" }),
  upload: <T>(path: string, form: FormData) => request<T>(path, { method: "POST", body: form }),
};

export interface Snapshot {
  symbol: string; name: string; market: Market; sector: string | null; date: string; close: number;
  change_pct: number | null; volume: number | null; volume_ratio: number | null; rsi14: number | null;
  macd_hist: number | null; sma50: number | null; sma200: number | null; roc20: number | null; roc60: number | null;
  volatility: number | null; trend: string; pe_ratio: number | null; pb_ratio: number | null; market_cap: number | null;
  rs_vs_index: number | null;
  data_status: string; source: string;
}

export interface Instrument {
  id: number; market: Market; symbol: string; name: string; sector: string | null; is_index: boolean;
}

export interface Signal {
  symbol: string; company_name: string; market: Market; action: string; as_of?: string;
  entry_zone?: number[]; stop_loss?: number; target_1?: number; target_2?: number; risk_reward?: number;
  model_confidence?: number; confidence_source?: string;
  ml_model?: { status: string; p_up?: number; model_id?: number; model_type?: string; horizon?: number; oos_auc?: number; note?: string };
  scores?: Record<string, number | null>; explanation: string;
  invalidation?: string[]; evidence?: Record<string, string[]>; regime?: string;
  data_quality?: { status: string; issues: string[]; warnings: string[] }; data_quality_status?: string;
  provenance?: { source: string; data_status: string; as_of: string } | null; generated_at?: string; disclaimer?: string;
}

export interface Bar { date: string; open: number; high: number; low: number; close: number; volume: number; data_status: string }

export const fmt = {
  num: (v: number | null | undefined, d = 2) =>
    v == null ? "—" : v.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }),
  pct: (v: number | null | undefined, d = 2) => (v == null ? "—" : `${v >= 0 ? "+" : ""}${(v * 100).toFixed(d)}%`),
};

/** CSV text from rows; text cells starting with = + - @ are prefixed with ' so spreadsheets don't run them. */
export function toCsv(rows: Record<string, unknown>[], columns?: string[]): string {
  const cols = columns ?? (rows[0] ? Object.keys(rows[0]) : []);
  const cell = (v: unknown) => {
    if (v == null) return "";
    let s = String(v);
    if (typeof v === "string" && /^[=+\-@\t\r]/.test(s)) s = "'" + s;
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return [cols.join(","), ...rows.map((r) => cols.map((c) => cell(r[c])).join(","))].join("\n") + "\n";
}

export function downloadCsv(name: string, rows: Record<string, unknown>[], columns?: string[]) {
  const url = URL.createObjectURL(new Blob([toCsv(rows, columns)], { type: "text/csv" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
