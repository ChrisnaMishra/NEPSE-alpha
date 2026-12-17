import { useState, type FormEvent } from "react";
import { api } from "../api";
import { ErrorBox } from "../components/ui";

export default function Login({ userExists, onLogin }: { userExists: boolean; onLogin: () => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<unknown>();
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(undefined);
    try { await api.post("/auth/login", { username, password }); onLogin(); }
    catch (x) { setErr(x); } finally { setBusy(false); }
  }

  return (
    <div className="h-full flex items-center justify-center p-4">
      <div className="w-full max-w-sm bg-ink-900 border border-ink-800 rounded-md p-6">
        <div className="mb-5">
          <div className="text-[15px] font-bold tracking-wide">AI TRADING</div>
          <div className="text-[10px] text-ink-500 tracking-[0.2em]">INTELLIGENCE HUB</div>
        </div>
        {userExists ? (
          <form onSubmit={submit} className="grid gap-3">
            <label className="field">Username<input className="input" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required /></label>
            <label className="field">Password<input className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
            <button className="btn" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
            <ErrorBox error={err} />
          </form>
        ) : (
          <div className="text-xs text-ink-300 space-y-2">
            <p>No user account exists yet. Create one from a terminal in the <code>backend</code> folder:</p>
            <pre className="bg-ink-950 border border-ink-800 rounded p-2 text-ink-100">python ..\scripts\create_user.py yourname</pre>
            <p>Then reload this page.</p>
          </div>
        )}
        <p className="text-[10px] text-ink-500 mt-4">Paper trading only. Real-money execution is disabled.</p>
      </div>
    </div>
  );
}
