import { useState, type FormEvent } from "react";
import { api } from "../api";
import { PasswordInput } from "../components/PasswordInput";
import { ErrorBox } from "../components/ui";
import { ShowCode } from "../components/RecoveryCode";
import { keepPickedBroker, TmsSignIn } from "../components/Account";

type Mode = "signin" | "setup" | "signup" | "recover";
const BUTTON: Record<Mode, string> = { signin: "Sign in", setup: "Create login", signup: "Create account", recover: "Set new password" };

export default function Login({ userExists, canCreate, canSignUp, onLogin }: { userExists: boolean; canCreate?: boolean; canSignUp?: boolean; onLogin: () => void }) {
  const enter = async () => { await keepPickedBroker(); onLogin(); };
  const [mode, setMode] = useState<Mode>(userExists ? "signin" : "setup");
  const [code, setCode] = useState("");
  const [newCode, setNewCode] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [err, setErr] = useState<unknown>();
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (mode !== "signin" && password !== repeat) { setErr(new Error("The two passwords are different.")); return; }
    setBusy(true); setErr(undefined);
    try {
      if (mode === "signup" || mode === "recover") {
        const r = await api.post<{ recovery_code: string }>(`/auth/${mode}`, mode === "signup" ? { username, password } : { username, recovery_code: code, new_password: password });
        setNewCode(r.recovery_code);
        return;
      }
      if (mode === "setup") await api.post("/auth/setup", { username, password });
      await api.post("/auth/login", { username, password });
      await enter();
    }
    catch (x) { setErr(x); } finally { setBusy(false); }
  }

  const go = (m: Mode) => { setMode(m); setPassword(""); setRepeat(""); setCode(""); setErr(undefined); };
  const fresh = mode !== "signin";

  return (
    <div className="h-full overflow-y-auto flex p-4">
      <div className="m-auto w-full max-w-sm bg-ink-900 border border-ink-800 rounded-md p-6">
        <div className="mb-5">
          <div className="text-[15px] font-bold tracking-wide">NEPSE</div>
          <div className="text-[10px] text-ink-500 tracking-[0.2em]">ALPHA</div>
        </div>
        {newCode ? <ShowCode code={newCode} onDone={enter} /> : userExists || canCreate ? (
          <form onSubmit={submit} className="grid gap-3">
            {mode === "setup" && <p className="text-xs text-ink-300">Create your login. It is saved only on this computer.</p>}
            {mode === "signup" && <p className="text-xs text-ink-300">Create a free account. We save your username and what you add, such as shares and watchlist. Don't use your TMS or MeroShare password here.</p>}
            {mode === "recover" && <p className="text-xs text-ink-300">Enter the recovery code you saved when you joined.</p>}
            <label className="field">Username<input className="input" autoComplete="username" autoCapitalize="none" spellCheck={false} minLength={mode === "signup" ? 3 : undefined} maxLength={mode === "signup" ? 32 : 64} pattern={mode === "signup" ? "[A-Za-z0-9][A-Za-z0-9_.\\-]*" : undefined} title={mode === "signup" ? "Letters, numbers, dot, dash or underscore" : undefined} value={username} onChange={(e) => setUsername(e.target.value)} required />{mode === "signup" && <span className="text-[10px] text-ink-500 normal-case">3 to 32 letters or numbers</span>}</label>
            {mode === "recover" && <label className="field">Recovery code<input className="input num" autoComplete="off" autoCapitalize="characters" maxLength={64} value={code} onChange={(e) => setCode(e.target.value)} required /></label>}
            <label className="field">{mode === "recover" ? "New password" : "Password"}<PasswordInput autoComplete={fresh ? "new-password" : "current-password"} minLength={fresh ? 10 : undefined} maxLength={256} value={password} onChange={(e) => setPassword(e.target.value)} required />{fresh && <span className="text-[10px] text-ink-500">At least 10 characters</span>}</label>
            {fresh && <label className="field">Repeat password<PasswordInput autoComplete="new-password" value={repeat} onChange={(e) => setRepeat(e.target.value)} required /></label>}
            <button className="btn" disabled={busy}>{busy ? "Please wait…" : BUTTON[mode]}</button>
            <ErrorBox error={err} />
            {mode === "signin" && <div className="flex flex-wrap justify-between gap-2 text-xs">
              {canSignUp && <button type="button" className="text-accent hover:underline cursor-pointer py-2" onClick={() => go("signup")}>Create an account</button>}
              <button type="button" className="text-ink-300 hover:underline cursor-pointer py-2" onClick={() => go("recover")}>Forgot password?</button>
            </div>}
            {(mode === "signup" || mode === "recover") && <button type="button" className="text-xs text-ink-300 hover:underline cursor-pointer py-2" onClick={() => go("signin")}>Back to sign in</button>}
          </form>
        ) : (
          <div className="text-xs text-ink-300 space-y-2">
            <p>No user account exists yet. Create one from a terminal in the <code>backend</code> folder:</p>
            <pre className="bg-ink-950 border border-ink-800 rounded p-2 text-ink-100">python ..\scripts\create_user.py yourname</pre>
            <p>Then reload this page.</p>
          </div>
        )}
        {!newCode && <TmsSignIn />}
        <p className="text-[10px] text-ink-500 mt-4">Paper trading only. Real-money execution is disabled.</p>
      </div>
    </div>
  );
}
