import { useState, type InputHTMLAttributes } from "react";

/** Password box with a Show button, so people can check what they typed. */
export function PasswordInput(props: Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "className">) {
  const [shown, setShown] = useState(false);
  return (
    <span className="flex gap-1">
      <input {...props} className="input flex-1" type={shown ? "text" : "password"} spellCheck={false} autoCapitalize="none" />
      <button type="button" className="btn-ghost text-[11px] normal-case" aria-pressed={shown}
        aria-label={shown ? "Hide password" : "Show password"} onClick={() => setShown(!shown)}>{shown ? "Hide" : "Show"}</button>
    </span>
  );
}
