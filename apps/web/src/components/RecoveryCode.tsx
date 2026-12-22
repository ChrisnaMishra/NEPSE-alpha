import { useState } from "react";
import { api } from "../api";
import { PasswordInput } from "./PasswordInput";
import { Card, ErrorBox } from "./ui";

/** Shown once: the server keeps only a hash, so it can't show the code again. */
export function ShowCode({ code, onDone }: { code: string; onDone: () => void }) {
  const [copied, setCopied] = useState(false);
  const [saved, setSaved] = useState(false);
  return (
    <div className="grid gap-3">
      <p className="text-xs text-ink-300">This is your <b>recovery code</b>. If you forget your password, it is how you get back in. It is shown only once, so write it down or save it somewhere private.</p>
      <div className="num select-all break-all rounded border border-ink-700 bg-ink-950 p-3 text-center text-[15px]">{code}</div>
      <button type="button" className="btn-ghost" onClick={() => navigator.clipboard.writeText(code).then(() => setCopied(true)).catch(() => undefined)}>{copied ? "Copied" : "Copy code"}</button>
      <label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} />I have saved my code</label>
      <button type="button" className="btn" disabled={!saved} onClick={onDone}>Continue</button>
    </div>
  );
}

export function RecoveryCard() {
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [err, setErr] = useState<unknown>();
  return (
    <Card className="edit-only" title="Recovery code">
      {code ? <ShowCode code={code} onDone={() => setCode("")} /> : (
        <form className="grid gap-2" onSubmit={async (e) => {
          e.preventDefault(); setErr(undefined);
          try { setCode((await api.post<{ recovery_code: string }>("/auth/recovery-code", { current_password: password })).recovery_code); setPassword(""); } catch (x) { setErr(x); }
        }}>
          <p className="text-xs text-ink-300">Get back in if you forget your password. A new code replaces the old one.</p>
          <label className="field">Current password<PasswordInput autoComplete="current-password" required maxLength={256} value={password} onChange={(e) => setPassword(e.target.value)} /></label>
          <button className="btn justify-self-start">Make a new code</button>
          <ErrorBox error={err} />
        </form>
      )}
    </Card>
  );
}

export function DeleteAccountCard({ onDeleted }: { onDeleted: () => void }) {
  const [password, setPassword] = useState("");
  const [sure, setSure] = useState(false);
  const [err, setErr] = useState<unknown>();
  return (
    <Card className="edit-only" title="Delete my account">
      <form className="grid gap-2" onSubmit={async (e) => {
        e.preventDefault(); setErr(undefined);
        try { await api.post("/auth/delete-account", { current_password: password }); onDeleted(); } catch (x) { setErr(x); }
      }}>
        <p className="text-xs text-ink-300">Deletes your login, shares, watchlist, alerts and practice trades. This can't be undone.</p>
        <label className="field">Current password<PasswordInput autoComplete="current-password" required maxLength={256} value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        <label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={sure} onChange={(e) => setSure(e.target.checked)} />Yes, delete everything</label>
        <button className="btn-ghost justify-self-start text-down disabled:opacity-50" disabled={!sure}>Delete my account</button>
        <ErrorBox error={err} />
      </form>
    </Card>
  );
}
