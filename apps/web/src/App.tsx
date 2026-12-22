import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import { ApiError, AUTH_EVENT, MARKETS, api, type Market } from "./api";
import { MarketProvider } from "./components/ui";
import Overview from "./pages/Overview";
import Markets from "./pages/Markets";
import Companies from "./pages/Companies";
import Scanner from "./pages/Scanner";
import Signals from "./pages/Signals";
import Analysts from "./pages/Analysts";
import ChartsPage from "./pages/ChartsPage";
import Backtest from "./pages/Backtest";
import Paper from "./pages/Paper";
import Portfolio from "./pages/Portfolio";
import Watchlist from "./pages/Watchlist";
import Research from "./pages/Research";
import Reports from "./pages/Reports";
import Alerts from "./pages/Alerts";
import SettingsPage from "./pages/Settings";
import Login from "./pages/Login";
import { TmsButton } from "./components/Account";
import { SETTINGS_EVENT, alertsToShow, inQuietHours, showNotification, type NewAlert, type UserSettings } from "./notify";

interface AuthStatus { authenticated: boolean; username: string | null; role?: string | null; must_change_password?: boolean; user_exists: boolean; can_create_user?: boolean; can_sign_up?: boolean; practice_only?: boolean; demo?: boolean }

function AlertBell({ username }: { username: string | null }) {
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    const key = `lastAlert:${username}`;
    let settings: UserSettings | undefined;
    const load = () => api.get<{ unread: number; events: NewAlert[] }>("/alerts/events?limit=20").then((r) => {
      setUnread(r.unread);
      const newest = Math.max(0, ...r.events.map((e) => e.id));
      const last = localStorage.getItem(key);
      // Until pop-ups are on, only remember the newest alert so old ones are not shown later.
      if (last === null || !settings?.notify_browser) { if (settings) localStorage.setItem(key, String(newest)); return; }
      if (inQuietHours(new Date().getHours(), settings.quiet_start, settings.quiet_end)) return; // shown afterwards
      const fresh = alertsToShow(r.events, Number(last), settings.notify_kinds);
      localStorage.setItem(key, String(newest));
      if (fresh.length) void showNotification(fresh.length === 1 ? "NEPSE Alpha alert" : `${fresh.length} new alerts`, fresh.slice(-3).map((e) => e.message).join("\n"));
    }).catch(() => undefined);
    const loadSettings = () => api.get<UserSettings>("/me/settings").then((s) => { settings = s; }).catch(() => undefined).then(load);
    loadSettings();
    window.addEventListener(SETTINGS_EVENT, loadSettings);
    const t = window.setInterval(load, 60_000);
    window.addEventListener("hub:alerts", load);
    return () => { window.clearInterval(t); window.removeEventListener("hub:alerts", load); window.removeEventListener(SETTINGS_EVENT, loadSettings); };
  }, [username]);
  return (
    <NavLink to="/alerts" className="relative btn-ghost text-[11px] py-0.5" aria-label={`Alerts, ${unread} unread`} title="Alerts">
      Alerts{unread > 0 && <span className="ml-1 rounded-full bg-down px-1.5 text-[10px] font-bold text-white">{unread}</span>}
    </NavLink>
  );
}

const NAV = [
  ["/", "Overview"], ["/markets", "Markets"], ["/companies", "NEPSE Companies"], ["/scanner", "Stock Scanner"], ["/signals", "AI Signals"],
  ["/analysts", "AI Analyst Team"], ["/charts", "Charts"], ["/backtest", "Backtesting"], ["/paper", "Paper Trading"],
  ["/portfolio", "Portfolio"], ["/watchlist", "Watchlist"], ["/research", "Research"], ["/reports", "Reports"],
  ["/settings", "Settings"],
] as const;

export default function App() {
  const [market, setMarket] = useState<Market>(() => (localStorage.getItem("market") as Market) || "NP");
  const [navOpen, setNavOpen] = useState(false);
  const choose = (m: Market) => { setMarket(m); localStorage.setItem("market", m); };
  const [auth, setAuth] = useState<AuthStatus>();
  const [unreachable, setUnreachable] = useState<string>();
  const refreshAuth = useCallback(() => {
    api.get<AuthStatus>("/auth/status").then((status) => { setAuth(status); setUnreachable(undefined); })
      .catch((x) => setUnreachable(x instanceof ApiError && x.status === 429 ? x.message : "The server can't be reached. It may still be starting."));
  }, []);
  useEffect(() => {
    if (auth || !unreachable) return;
    const t = window.setInterval(refreshAuth, 4000);
    return () => window.clearInterval(t);
  }, [auth, unreachable, refreshAuth]);
  useEffect(() => {
    refreshAuth();
    window.addEventListener(AUTH_EVENT, refreshAuth);
    return () => window.removeEventListener(AUTH_EVENT, refreshAuth);
  }, [refreshAuth]);
  async function logout() {
    await api.post("/auth/logout", {}).catch(() => undefined);
    refreshAuth();
  }

  if (!auth) return <div role="status" className="p-6 text-ink-300">{unreachable ? `${unreachable} Trying again…` : "Loading…"}</div>;
  if (!auth.authenticated) return <Login userExists={auth.user_exists} canCreate={auth.can_create_user} canSignUp={auth.can_sign_up} onLogin={refreshAuth} />;
  return (
    <MarketProvider value={{ market, setMarket: choose }}>
      <BrowserRouter>
        <div className={`flex h-full ${auth.demo ? "view-only" : auth.role === "admin" && !auth.practice_only ? "" : "member"}`}>
          {navOpen && <div className="md:hidden fixed inset-0 z-10 bg-black/60" onClick={() => setNavOpen(false)} aria-hidden />}
          <aside className={`${navOpen ? "flex" : "hidden"} md:flex fixed md:static z-20 inset-y-0 left-0 w-52 shrink-0 flex-col bg-ink-900 border-r border-ink-800`}>
            <div className="px-4 py-3 border-b border-ink-800">
              <div className="text-[13px] font-bold tracking-wide">NEPSE</div>
              <div className="text-[10px] text-ink-500 tracking-[0.2em]">ALPHA</div>
            </div>
            <nav className="flex-1 overflow-y-auto py-2">
              {NAV.map(([to, label]) => (
                <NavLink key={to} to={to} end={to === "/"} onClick={() => setNavOpen(false)}
                  className={({ isActive }) => `block px-4 py-1.5 ${isActive ? "bg-ink-800 text-white border-l-2 border-accent" : "text-ink-300 hover:text-white border-l-2 border-transparent"}`}>
                  {label}
                </NavLink>
              ))}
            </nav>
            <div className="px-4 py-2 text-[10px] text-ink-500 border-t border-ink-800">PAPER MODE · real-money execution disabled</div>
          </aside>
          <div className="flex-1 flex flex-col min-w-0">
            <header className="flex flex-wrap items-center gap-2 sm:gap-3 px-2 sm:px-4 py-1.5 min-h-11 border-b border-ink-800 bg-ink-900">
              <button className="md:hidden btn-ghost" onClick={() => setNavOpen(!navOpen)} aria-label="Menu">☰</button>
              <div className="flex rounded border border-ink-700 overflow-hidden">
                {MARKETS.map((m) => (
                  <button key={m.code} onClick={() => choose(m.code)}
                    className={`px-3 py-1 text-xs ${market === m.code ? "bg-accent text-white" : "text-ink-300 hover:bg-ink-800"}`}>
                    {m.label}
                  </button>
                ))}
              </div>
              <div className="ml-auto text-[11px] text-ink-500 hidden lg:block">Educational analysis only. Not investment advice.</div>
              {market === "NP" && <TmsButton />}
              <AlertBell username={auth.username} />
              {auth.demo ? (
                <a className="btn-ghost text-[11px] py-0.5" href="https://github.com/ChrisnaMishra/NEPSE-alpha" target="_blank" rel="noopener">GitHub</a>
              ) : (<>
                <span className="text-[11px] text-ink-300 hidden sm:inline">{auth.username}</span>
                <button className="btn-ghost text-[11px] py-0.5" onClick={logout}>Sign out</button>
              </>)}
            </header>
            {auth.must_change_password && <div role="note" className="border-b border-warn/40 bg-warn/10 text-amber-200 px-3 py-1.5 text-xs">
              The owner of this app set your password. <NavLink to="/settings" className="underline">Change it in Settings</NavLink> so only you know it.
            </div>}
            {auth.practice_only && <div role="note" className="border-b border-warn/40 bg-warn/10 text-amber-200 px-3 py-1.5 text-xs">
              <b>Practice prices.</b> The DEMO stocks, their prices and signals are made up, not real NEPSE data. Not investment advice.
            </div>}
            {auth.demo && <div role="note" className="border-b border-warn/40 bg-warn/10 text-amber-200 px-3 py-1.5 text-xs">
              <b>Public demo.</b> The company list is real, but the DEMO stocks, their prices and signals are made up. View only. Not investment advice.
            </div>}
            <main className="flex-1 overflow-y-auto p-2 pb-20 sm:p-4 sm:pb-4">
              <Routes>
                <Route path="/" element={<Overview />} />
                <Route path="/markets" element={<Markets />} />
                <Route path="/companies" element={<Companies />} />
                <Route path="/scanner" element={<Scanner />} />
                <Route path="/signals" element={<Signals />} />
                <Route path="/analysts" element={<Analysts />} />
                <Route path="/charts" element={<ChartsPage />} />
                <Route path="/backtest" element={<Backtest />} />
                <Route path="/paper" element={<Paper />} />
                <Route path="/portfolio" element={<Portfolio />} />
                <Route path="/watchlist" element={<Watchlist />} />
                <Route path="/research" element={<Research />} />
                <Route path="/reports" element={<Reports />} />
                <Route path="/settings" element={<SettingsPage demo={auth.demo} owner={auth.role === "admin"} username={auth.username} onPasswordChanged={refreshAuth} />} />
                <Route path="/alerts" element={<Alerts />} />
              </Routes>
            </main>
            <nav aria-label="Primary mobile navigation" className="md:hidden fixed bottom-0 inset-x-0 z-30 grid grid-cols-5 border-t border-ink-700 bg-ink-900/95 backdrop-blur pb-[env(safe-area-inset-bottom)]">
              {[
                ["/", "Home"],
                ["/markets", "Markets"],
                ["/scanner", "Scan"],
                ["/portfolio", "Portfolio"],
                ["/paper", "Paper"],
              ].map(([to, label]) => (
                <NavLink key={to} to={to} end={to === "/"}
                  className={({ isActive }) => `flex min-h-14 flex-col items-center justify-center gap-0.5 px-1 text-[10px] ${isActive ? "text-accent" : "text-ink-400"}`}>
                  <span aria-hidden="true" className="text-base">{({Home:"⌂",Markets:"▥",Scan:"⌕",Portfolio:"▤",Paper:"⇄"} as Record<string,string>)[label]}</span>
                  <span>{label}</span>
                </NavLink>
              ))}
            </nav>
          </div>
        </div>
      </BrowserRouter>
    </MarketProvider>
  );
}
