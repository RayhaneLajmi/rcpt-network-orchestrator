import { FormEvent, useState } from "react";
import { post, User } from "../api";
import { useAuth } from "../auth";
import { Alert, Field, Page } from "../ui";

export default function ChangePassword({ forced = false }: { forced?: boolean }) {
  const { setUser, logout } = useAuth();
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [msg, setMsg] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (next !== again) { setMsg({ kind: "error", text: "New passwords do not match." }); return; }
    try {
      setUser(await post<User>("/auth/change-password", { current_password: cur, new_password: next }));
      setCur(""); setNext(""); setAgain("");
      setMsg({ kind: "ok", text: "Password updated. Other sessions were signed out." });
    } catch (ex: any) { setMsg({ kind: "error", text: ex.message }); }
  };

  const form = (
    <form className="card narrow" onSubmit={submit}>
      {forced && <p className="muted">An administrator set a temporary password for you. Choose your own to continue.</p>}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      <Field label="Current password"><input type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} required /></Field>
      <Field label="New password" hint="At least 10 characters, mixing letters with digits or symbols."><input type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} required /></Field>
      <Field label="Confirm new password"><input type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} required /></Field>
      <div className="row"><button className="primary">Update password</button>{forced && <button type="button" className="ghost" onClick={logout}>Sign out</button>}</div>
    </form>
  );
  return forced ? <div className="login-wrap">{form}</div> : <Page title="Change password">{form}</Page>;
}
