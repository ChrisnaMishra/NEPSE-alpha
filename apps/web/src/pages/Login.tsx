import { useState, type FormEvent } from "react";
import { api } from "../api";
import { PasswordInput } from "../components/PasswordInput";
import { ErrorBox } from "../components/ui";

export default function Login({ userExists, canCreate, onLogin }: { userExists: boolean; canCreate?: boolean; onLogin: () => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [err, setErr] = useState<unknown>();
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!userExists && password !== repeat) { setErr(new Error("The two passwords are different.")); return; }
    setBusy(true); setErr(undefined);
    try {
      if (!userExists) await api.post("/auth/setup", { username, password });
      await api.post("/auth/login", { username, password });
      onLogin();
    }
    catch (x) { setErr(x); } finally { setBusy(false); }
  }

  return (
    <div className="h-full flex items-center justify-center p-4">
      <div className="w-full max-w-sm bg-ink-900 border border-ink-800 rounded-md p-6">
        <div className="mb-5">
          <div className="text-[15px] font-bold tracking-wide">NEPSE</div>
          <div className="text-[10px] text-ink-500 tracking-[0.2em]">ALPHA</div>
        </div>
        {userExists || canCreate ? (
          <form onSubmit={submit} className="grid gap-3">
            {!userExists && <p className="text-xs text-ink-300">Create your login. It is saved only on this computer.</p>}
            <label className="field">Username<input className="input" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required /></label>
            <label className="field">Password<PasswordInput autoComplete={userExists ? "current-password" : "new-password"} minLength={userExists ? undefined : 10} value={password} onChange={(e) => setPassword(e.target.value)} required />{!userExists && <span className="text-[10px] text-ink-500">At least 10 characters</span>}</label>
            {!userExists && <label className="field">Repeat password<PasswordInput autoComplete="new-password" value={repeat} onChange={(e) => setRepeat(e.target.value)} required /></label>}
            <button className="btn" disabled={busy}>{busy ? "Please wait…" : userExists ? "Sign in" : "Create login"}</button>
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
