import { useState } from "react";
import { api } from "../api";
import { Card, ErrorBox, useAsync } from "../components/ui";
import { BrokerCard, LoginsCard, NotificationCard } from "../components/Account";
import { PasswordInput } from "../components/PasswordInput";
import { DeleteAccountCard, RecoveryCard } from "../components/RecoveryCode";
import { AlphaRefresh } from "../components/AlphaRefresh";

export default function SettingsPage({ demo, owner, username, onPasswordChanged }: { demo?: boolean; owner: boolean; username: string | null; onPasswordChanged: () => void }) {
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [passwordMessage, setPasswordMessage] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const [savingPassword, setSavingPassword] = useState(false);
  const h = useAsync(() => api.get<{ status: string; app: string; real_trading_enabled: boolean }>("/health"), []);
  const r = useAsync(() => api.get<{ status: string; database: string; providers: { market: string; provider: string; configured: boolean; note: string }[] }>("/health/ready"), []);
  return (
    <div className="grid gap-3 md:grid-cols-2 items-start">
      <BrokerCard demo={demo} />
      <NotificationCard />
      {owner && <LoginsCard me={username} />}
      <Card title="System health">
        <ErrorBox error={h.error || r.error} />
        <table className="data"><tbody>
          <tr><td>API</td><td className={h.data?.status === "ok" ? "text-up" : "text-down"}>{h.data?.status ?? "unreachable"}</td></tr>
          <tr><td>Database</td><td className={r.data?.database === "ok" ? "text-up" : "text-down"}>{r.data?.database ?? "unknown"}</td></tr>
          <tr><td>Real-money trading</td><td className="text-up">{h.data ? (h.data.real_trading_enabled ? "ENABLED (unexpected!)" : "Disabled (by design)") : "—"}</td></tr>
          <tr><td>LLM provider</td><td>None (local deterministic analysis)</td></tr>
        </tbody></table>
      </Card>
      <Card className="edit-only" title="Change password">
        <form className="grid gap-2" onSubmit={async (event) => {
          event.preventDefault();
          setPasswordMessage("");
          setPasswordError("");
          if (newPassword !== confirmPassword) { setPasswordError("New passwords do not match."); return; }
          if (newPassword.length < 10) { setPasswordError("Use at least 10 characters for the new password."); return; }
          setSavingPassword(true);
          try {
            await api.post("/auth/password", { current_password: currentPassword, new_password: newPassword });
            setCurrentPassword(""); setNewPassword(""); setConfirmPassword("");
            onPasswordChanged();
            setPasswordMessage("Password changed. Other active sessions have been signed out.");
          } catch (error) {
            setPasswordError(error instanceof Error ? error.message : "Could not change password.");
          } finally { setSavingPassword(false); }
        }}>
          <label className="grid gap-1 text-xs text-ink-300">Current password
            <PasswordInput autoComplete="current-password" value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)} required maxLength={256} />
          </label>
          <label className="grid gap-1 text-xs text-ink-300">New password
            <PasswordInput autoComplete="new-password" value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)} required minLength={10} maxLength={256} />
          </label>
          <label className="grid gap-1 text-xs text-ink-300">Confirm new password
            <PasswordInput autoComplete="new-password" value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)} required minLength={10} maxLength={256} />
          </label>
          {passwordError && <p role="alert" className="text-xs text-down">{passwordError}</p>}
          {passwordMessage && <p role="status" className="text-xs text-up">{passwordMessage}</p>}
          <button className="btn justify-self-start" type="submit" disabled={savingPassword}>
            {savingPassword ? "Updating…" : "Update password"}
          </button>
        </form>
      </Card>
      <RecoveryCard />
      {!owner && !demo && <DeleteAccountCard onDeleted={onPasswordChanged} />}
      <Card className="edit-only owner-only" title="Configuration">
        <p className="text-ink-300 text-xs">Settings are read from the <code>.env</code> file in the project root (copy <code>.env.example</code>). API keys are never shown or stored in the browser.</p>
        <ul className="list-disc ml-5 mt-2 text-xs text-ink-300">
          {(r.data?.providers ?? []).map((p, i) => <li key={i}>{p.market} · {p.provider}: {p.configured ? "ready" : "not configured"}</li>)}
        </ul>
      </Card>
      <AlphaRefresh configured={!!r.data?.providers.find((p) => p.provider === "alpha_vantage")?.configured} />
    </div>
  );
}
