import { FormEvent, useState } from "react";
import { post, User } from "../api";
import { useAuth } from "../auth";
import { Alert, Field } from "../ui";

export default function Login() {
  const { setupRequired, setupTokenRequired, setUser, refresh } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [token, setToken] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr("");
    if (setupRequired && password !== confirm) { setErr("Passwords do not match."); return; }
    setBusy(true);
    try {
      const u = setupRequired
        ? await post<User>("/auth/setup", { username, password, setup_token: token || null })
        : await post<User>("/auth/login", { username, password });
      setUser(u);
      if (setupRequired) await refresh();
    } catch (ex: any) { setErr(ex.message); } finally { setBusy(false); }
  };

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={submit}>
        <div className="brand"><span className="logo">R</span><div><strong>RCPT</strong><small>Network Orchestrator</small></div></div>
        <h1>{setupRequired ? "Create the administrator account" : "Sign in"}</h1>
        {setupRequired && <p className="muted">First run: this account will have full control. Use a strong password (10+ characters, mixing letters and digits or symbols).</p>}
        <Alert>{err}</Alert>
        <Field label="Username" hint={setupRequired ? "3–32 characters: letters, digits, . _ - (no spaces or @)" : undefined}>
          <input autoFocus autoComplete="username" autoCapitalize="none" autoCorrect="off" spellCheck={false} value={username} onChange={(e) => setUsername(e.target.value)} required />
        </Field>
        <Field label="Password" hint={setupRequired ? "At least 10 characters, mixing letters with digits or symbols." : undefined}>
          <input type="password" autoComplete={setupRequired ? "new-password" : "current-password"} value={password} onChange={(e) => setPassword(e.target.value)} required />
        </Field>
        {setupRequired && <Field label="Confirm password"><input type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required /></Field>}
        {setupRequired && setupTokenRequired && <Field label="Setup token" hint="Set by the server operator in RCPT_SETUP_TOKEN."><input value={token} onChange={(e) => setToken(e.target.value)} required autoCapitalize="none" autoCorrect="off" spellCheck={false} autoComplete="off" /></Field>}
        <button className="primary wide" disabled={busy}>{busy ? "Please wait…" : setupRequired ? "Create account" : "Sign in"}</button>
      </form>
    </div>
  );
}
