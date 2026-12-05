import { FormEvent, useEffect, useState } from "react";
import { get, put } from "../api";
import { useAuth } from "../auth";
import { Alert, Field, Page } from "../ui";

interface S { ssh_username: string; ssh_port: number; default_subnet: string; timeout_seconds: number; ssh_trust_first_use: boolean }

export default function Settings() {
  const { can } = useAuth();
  const [s, setS] = useState<S | null>(null);
  const [msg, setMsg] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  useEffect(() => { get<S>("/settings").then(setS).catch((e) => setMsg({ kind: "error", text: e.message })); }, []);
  if (!s) return <Page title="Settings">{msg && <Alert kind={msg.kind}>{msg.text}</Alert>}</Page>;

  const ro = !can("admin");
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try { setS(await put<S>("/settings", s)); setMsg({ kind: "ok", text: "Settings saved." }); } catch (ex: any) { setMsg({ kind: "error", text: ex.message }); }
  };
  return (
    <Page title="Provisioning defaults">
      <form className="card narrow" onSubmit={submit}>
        {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
        {ro && <p className="muted">Only administrators can change these.</p>}
        <Field label="Default SSH username"><input disabled={ro} value={s.ssh_username} onChange={(e) => setS({ ...s, ssh_username: e.target.value })} required /></Field>
        <Field label="Default SSH port"><input disabled={ro} type="number" min={1} max={65535} value={s.ssh_port} onChange={(e) => setS({ ...s, ssh_port: Number(e.target.value) })} required /></Field>
        <Field label="Default discovery subnet"><input disabled={ro} value={s.default_subnet} onChange={(e) => setS({ ...s, default_subnet: e.target.value })} required /></Field>
        <Field label="Timeout (seconds)"><input disabled={ro} type="number" min={1} max={300} value={s.timeout_seconds} onChange={(e) => setS({ ...s, timeout_seconds: Number(e.target.value) })} required /></Field>
        <label className="check">
          <input type="checkbox" disabled={ro} checked={!!s.ssh_trust_first_use} onChange={(e) => setS({ ...s, ssh_trust_first_use: e.target.checked })} />
          <span>
            <strong>Trust new routers automatically</strong>
            <small>Accept a router's SSH host key the first time RCPT connects to it, so you don't have to add each one by hand.
              If a router RCPT already knows ever presents a <em>different</em> key, the connection is still blocked as a possible impersonation.</small>
          </span>
        </label>
        {!ro && <button className="primary">Save</button>}
      </form>
    </Page>
  );
}
