import { useEffect, useState, type FormEvent } from "react";
import { NavLink } from "react-router-dom";
import { api } from "../api";
import { SETTINGS_EVENT, showNotification, type UserSettings } from "../notify";
import { PasswordInput } from "./PasswordInput";
import { Card, ErrorBox, useAsync } from "./ui";

interface Broker { number: number; name: string; tms_url: string | null }
interface Login { id: number; username: string; role: string; active: boolean; must_change_password: boolean; created_at: string; last_login_at: string | null }

const save = async (patch: Partial<Omit<UserSettings, "broker">> & { broker_number?: number | null }) => {
  const saved = await api.patch<UserSettings>("/me/settings", patch);
  window.dispatchEvent(new Event(SETTINGS_EVENT));
  return saved;
};

function TmsLink({ url, label, className }: { url: string; label: string; className: string }) {
  return <a className={className} href={url} target="_blank" rel="noopener noreferrer" title={`Opens ${new URL(url).host}`}>{label}</a>;
}

/** Header shortcut to the chosen broker's own TMS page. */
export function TmsButton() {
  const [settings, setSettings] = useState<UserSettings>();
  useEffect(() => {
    const load = () => api.get<UserSettings>("/me/settings").then(setSettings).catch(() => undefined);
    load();
    window.addEventListener(SETTINGS_EVENT, load);
    return () => window.removeEventListener(SETTINGS_EVENT, load);
  }, []);
  if (!settings) return null;
  const style = "btn-ghost text-[11px] py-0.5 inline-flex items-center";
  if (settings.broker?.tms_url) return <TmsLink url={settings.broker.tms_url} label="Open TMS ↗" className={style} />;
  return <NavLink to="/settings" className={style}>{settings.broker ? "My broker" : "Choose broker"}</NavLink>;
}

const REMEMBERED = "nepse-alpha-broker";
const remembered = () => { try { return Number(localStorage.getItem(REMEMBERED)) || null; } catch { return null; } };

/** After signing in, keep the broker picked on the sign-in window unless one is already saved. */
export async function keepPickedBroker() {
  const number = remembered();
  if (!number) return;
  try {
    const mine = await api.get<UserSettings>("/me/settings");
    if (!mine.broker) await save({ broker_number: number });
  } catch { /* the broker can still be chosen in Settings */ }
}

/** The sign-in window's way to the broker's own TMS page. It takes no broker username or password. */
export function TmsSignIn() {
  const brokers = useAsync(() => api.get<Broker[]>("/brokers"), []);
  const [number, setNumber] = useState(remembered);
  const broker = brokers.data?.find((b) => b.number === number);
  function choose(value: string) {
    setNumber(Number(value) || null);
    try { if (value) localStorage.setItem(REMEMBERED, value); else localStorage.removeItem(REMEMBERED); } catch { /* only for this visit */ }
  }
  return (
    <section aria-label="Broker TMS login" className="mt-5 pt-4 border-t border-ink-800 grid gap-3">
      <label className="field">Broker TMS login<select className="input w-full" value={broker ? broker.number : ""} onChange={(e) => choose(e.target.value)}>
        <option value="">Choose your broker…</option>
        {(brokers.data ?? []).map((b) => <option key={b.number} value={b.number}>{b.number} · {b.name}</option>)}
      </select></label>
      <ErrorBox error={brokers.error} />
      {broker?.tms_url && <TmsLink url={broker.tms_url} label="Log in to TMS ↗" className="btn flex items-center justify-center" />}
      {broker && !broker.tms_url && <p role="status" className="text-xs text-amber-200">We found no working TMS address for this broker. Ask the broker for its trading website.</p>}
      {(!broker || broker.tms_url) && <p className="text-[11px] text-ink-300">{broker?.tms_url ? <>Opens {new URL(broker.tms_url).host} in a new tab. Type your TMS password only there.</> : "Opens your broker's own login page."} It does not sign you in to NEPSE Alpha.</p>}
    </section>
  );
}

export function BrokerCard({ demo }: { demo?: boolean }) {
  const brokers = useAsync(() => api.get<Broker[]>("/brokers"), []);
  const mine = useAsync(() => api.get<UserSettings>("/me/settings"), []);
  const [picked, setPicked] = useState<number | null>();
  const [err, setErr] = useState<unknown>();
  const number = picked === undefined ? mine.data?.broker?.number ?? null : picked;
  const broker = brokers.data?.find((b) => b.number === number);
  async function choose(value: string) {
    const next = value ? Number(value) : null;
    setErr(undefined); setPicked(next);
    if (demo) return;
    try { await save({ broker_number: next }); } catch (x) { setPicked(undefined); setErr(x); }
  }
  return (
    <Card title="My broker (Nepal)">
      <ErrorBox error={err ?? brokers.error ?? mine.error} />
      <label className="field">Broker<select className="input" value={number ?? ""} onChange={(e) => choose(e.target.value)}>
        <option value="">Choose your broker…</option>
        {(brokers.data ?? []).map((b) => <option key={b.number} value={b.number}>{b.number} · {b.name}</option>)}
      </select></label>
      {broker?.tms_url && <div className="mt-3 flex flex-wrap items-center gap-2">
        <TmsLink url={broker.tms_url} label="Open TMS ↗" className="btn inline-flex items-center" />
        <span className="text-xs text-ink-300">{new URL(broker.tms_url).host}</span>
      </div>}
      {broker && !broker.tms_url && <p role="status" className="mt-3 text-xs text-amber-200">
        We found no working TMS address for this broker. Ask the broker for its trading website.</p>}
      <p className="text-[11px] text-ink-500 mt-3">Sign in on your broker's own page. NEPSE Alpha never asks for or saves your TMS password.</p>
    </Card>
  );
}

const HOURS = Array.from({ length: 24 }, (_, h) => h);

export function NotificationCard() {
  const kinds = useAsync(() => api.get<Record<string, { description: string }>>("/alerts/kinds"), []);
  const mine = useAsync(() => api.get<UserSettings>("/me/settings"), []);
  const [form, setForm] = useState<UserSettings>();
  const [err, setErr] = useState<unknown>();
  const [msg, setMsg] = useState("");
  useEffect(() => { if (mine.data) setForm(mine.data); }, [mine.data]);
  if (!form) return <Card className="edit-only" title="Notifications"><ErrorBox error={mine.error} /></Card>;
  const set = (patch: Partial<UserSettings>) => { setMsg(""); setForm({ ...form, ...patch }); };
  const all = Object.keys(kinds.data ?? {});
  const chosen = form.notify_kinds ?? all;
  const quiet = form.quiet_start != null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!form) return;
    setErr(undefined); setMsg("");
    try {
      let note = "";
      if (form.notify_browser) {
        const answer = "Notification" in window ? await Notification.requestPermission() : "unsupported";
        if (answer !== "granted") note = " But this browser is blocking pop-ups. Allow notifications for this site in your browser settings.";
      }
      setForm(await save({
        notify_browser: form.notify_browser, quiet_start: form.quiet_start, quiet_end: form.quiet_end,
        notify_kinds: chosen.length === all.length ? null : chosen, email: form.email?.trim() || null,
      }));
      setMsg(`Saved.${note}`);
    } catch (x) { setErr(x); }
  }
  return (
    <Card className="edit-only" title="Notifications">
      <form className="grid gap-3 text-xs text-ink-300" onSubmit={submit}>
        <label className="flex items-center gap-2"><input type="checkbox" checked={form.notify_browser} onChange={(e) => set({ notify_browser: e.target.checked })} />
          Show a pop-up on this device when an alert triggers</label>
        <fieldset className="grid gap-1"><legend className="mb-1">Tell me about</legend>
          {all.map((k) => <label key={k} className="flex items-center gap-2"><input type="checkbox" checked={chosen.includes(k)}
            onChange={(e) => set({ notify_kinds: e.target.checked ? [...chosen, k] : chosen.filter((x) => x !== k) })} />{kinds.data?.[k].description}</label>)}
        </fieldset>
        <label className="flex items-center gap-2"><input type="checkbox" checked={quiet}
          onChange={(e) => set(e.target.checked ? { quiet_start: 22, quiet_end: 7 } : { quiet_start: null, quiet_end: null })} />Quiet hours</label>
        {quiet && <div className="flex items-center gap-2">
          {(["quiet_start", "quiet_end"] as const).map((k) => <label key={k} className="field">{k === "quiet_start" ? "From" : "Until"}
            <select className="input" value={form[k] ?? 0} onChange={(e) => set({ [k]: Number(e.target.value) })}>
              {HOURS.map((h) => <option key={h} value={h}>{String(h).padStart(2, "0")}:00</option>)}</select></label>)}
        </div>}
        <label className="field">Email (optional)<input className="input" type="email" maxLength={254} autoComplete="email" value={form.email ?? ""} onChange={(e) => set({ email: e.target.value })} />
          <span className="text-[11px] normal-case text-ink-500">Saved for later. The app does not send emails yet.</span></label>
        <div className="flex gap-2">
          <button className="btn">Save</button>
          <button type="button" className="btn-ghost" onClick={async () => {
            if ("Notification" in window && await Notification.requestPermission() === "granted") { await showNotification("NEPSE Alpha", "Test notification. It works."); setMsg("Test sent."); }
            else setMsg("This browser is blocking pop-ups. Allow notifications for this site in your browser settings.");
          }}>Send a test</button>
        </div>
        {msg && <p role="status" className="text-xs text-up">{msg}</p>}
        <ErrorBox error={err} />
        <p className="text-[11px] text-ink-500">Pop-ups work while NEPSE Alpha is open in a tab or installed as an app.</p>
      </form>
    </Card>
  );
}

const when = (t: string | null) => (t ? new Date(/[Z+]/.test(t.slice(10)) ? t : `${t}Z`).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "Never");

/** Owner only: who may sign in. Saved passwords are scrambled, so nobody can look one up. */
export function LoginsCard({ me }: { me: string | null }) {
  const users = useAsync(() => api.get<Login[]>("/admin/users"), []);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [resetting, setResetting] = useState<Login>();
  const [newPassword, setNewPassword] = useState("");
  const [err, setErr] = useState<unknown>();
  const [msg, setMsg] = useState("");
  async function act(fn: () => Promise<unknown>, done: string) {
    setErr(undefined); setMsg("");
    try { await fn(); users.reload(); setMsg(done); return true; } catch (x) { setErr(x); return false; }
  }
  return (
    <Card title="Who can sign in">
      <table className="data"><thead><tr><th>Username</th><th>Role</th><th>Status</th><th>Last sign-in</th><th></th></tr></thead><tbody>
        {(users.data ?? []).map((u) => <tr key={u.id}><td>{u.username}</td><td>{u.role === "admin" ? "Owner" : "User"}</td>
          <td className={u.active ? "text-up" : "text-down"}>{u.active ? "Allowed" : "Blocked"}</td><td>{when(u.last_login_at)}</td>
          <td>{u.username !== me && <span className="flex gap-1">
            <button className="btn-ghost text-[11px] py-0" onClick={() => act(() => api.patch(`/admin/users/${u.id}`, { active: !u.active }), u.active ? `${u.username} is blocked and signed out.` : `${u.username} can sign in again.`)}>{u.active ? "Block" : "Allow"}</button>
            <button className="btn-ghost text-[11px] py-0" onClick={() => { setResetting(u); setNewPassword(""); }}>New password</button></span>}</td></tr>)}
      </tbody></table>
      {resetting && <form className="mt-3 grid gap-2 border border-ink-800 rounded p-3" onSubmit={async (e) => {
        e.preventDefault();
        if (await act(() => api.post(`/admin/users/${resetting.id}/password`, { password: newPassword }), `New password saved for ${resetting.username}. Give it to them privately.`)) setResetting(undefined);
      }}>
        <label className="field">New password for {resetting.username}<PasswordInput autoComplete="new-password" minLength={10} maxLength={256} required value={newPassword} onChange={(e) => setNewPassword(e.target.value)} /></label>
        <div className="flex gap-2"><button className="btn">Save</button><button type="button" className="btn-ghost" onClick={() => setResetting(undefined)}>Cancel</button></div>
      </form>}
      <form className="mt-4 grid gap-2" onSubmit={async (e) => {
        e.preventDefault();
        if (await act(() => api.post("/admin/users", { username, password }), `${username} can now sign in. Give them the password privately.`)) { setUsername(""); setPassword(""); }
      }}>
        <label className="field">Add a user<input className="input" autoComplete="off" maxLength={64} required placeholder="Username" value={username} onChange={(e) => setUsername(e.target.value)} /></label>
        <label className="field">First password (at least 10 characters)<PasswordInput autoComplete="new-password" minLength={10} maxLength={256} required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        <button className="btn justify-self-start">Add user</button>
      </form>
      {msg && <p role="status" className="mt-2 text-xs text-up">{msg}</p>}
      <div className="mt-2"><ErrorBox error={err ?? users.error} /></div>
      <p className="text-[11px] text-ink-500 mt-2">New users are asked to change this password. After that nobody can see it, not even you. If they forget it, give them a new one.</p>
    </Card>
  );
}
