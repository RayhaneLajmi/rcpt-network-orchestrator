import { useState } from "react";
import { del, get, patch, post, Role, SecEvent, User } from "../api";
import { useAuth } from "../auth";
import { Alert, Badge, confirmDelete, Field, FormModal, fmtDate, Page, Table, useLoad } from "../ui";

const ROLES: Role[] = ["admin", "operator", "viewer"];

export default function Users() {
  const { user: me } = useAuth();
  const users = useLoad(() => get<User[]>("/users"));
  const events = useLoad(() => get<SecEvent[]>("/security-events?limit=100"));
  const [adding, setAdding] = useState(false);
  const [resetFor, setResetFor] = useState<User | null>(null);
  const [err, setErr] = useState("");

  const update = async (u: User, body: object) => {
    setErr("");
    try { await patch(`/users/${u.id}`, body); await users.reload(); await events.reload(); } catch (e: any) { setErr(e.message); }
  };

  return (
    <Page title="Users & security" actions={<button className="primary" onClick={() => setAdding(true)}>Add user</button>}>
      <Alert>{users.error || err}</Alert>
      <Table rows={users.data ?? []} cols={[
        { head: "Username", cell: (u) => <strong>{u.username}</strong> },
        { head: "Role", cell: (u) => (
          <select value={u.role} disabled={u.id === me?.id} onChange={(e) => update(u, { role: e.target.value })}>{ROLES.map((r) => <option key={r}>{r}</option>)}</select>
        ) },
        { head: "State", cell: (u) => <>{u.is_active ? <Badge tone="ok">active</Badge> : <Badge tone="bad">disabled</Badge>} {u.must_change_password && <Badge tone="warn">must change password</Badge>}</> },
        { head: "Last sign-in", cell: (u) => fmtDate(u.last_login_at) },
        { head: "", className: "actions", cell: (u) => (
          <>
            {/* Your own password is changed on the Change password page; resetting it here would sign you out. */}
            {u.id !== me?.id && <button className="ghost" onClick={() => setResetFor(u)}>Reset password</button>}
            {u.id !== me?.id && <button className="ghost" onClick={() => update(u, { is_active: !u.is_active })}>{u.is_active ? "Disable" : "Enable"}</button>}
            {u.id !== me?.id && <button className="danger" onClick={() => confirmDelete(`user ${u.username}`, () => del(`/users/${u.id}`), () => { users.reload(); events.reload(); }, setErr)}>Delete</button>}
          </>
        ) },
      ]} />

      <h2>Security events</h2>
      <Alert>{events.error}</Alert>
      <Table rows={events.data ?? []} empty="No events yet." cols={[
        { head: "When", cell: (e) => fmtDate(e.timestamp) },
        { head: "User", cell: (e) => e.username || "—" },
        { head: "Event", cell: (e) => <Badge tone={/failed|blocked|deleted/.test(e.event) ? "bad" : /ok|created|changed/.test(e.event) ? "ok" : "muted"}>{e.event}</Badge> },
        { head: "IP", cell: (e) => <code>{e.ip || "—"}</code> },
        { head: "Detail", cell: (e) => <span className="muted">{e.detail}</span> },
      ]} />

      {adding && <AddUser onClose={() => setAdding(false)} onSaved={() => { users.reload(); events.reload(); }} />}
      {resetFor && <Reset user={resetFor} onClose={() => setResetFor(null)} onSaved={() => { users.reload(); events.reload(); }} />}
    </Page>
  );
}

function AddUser({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({ username: "", password: "", role: "operator" as Role });
  return (
    <FormModal title="Add user" onClose={onClose} onSubmit={async () => { await post("/users", f); onSaved(); }}>
      <Field label="Username" hint="3–32 characters: letters, digits, . _ -"><input value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} required autoFocus autoComplete="off" /></Field>
      <Field label="Role"><select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value as Role })}>{ROLES.map((r) => <option key={r}>{r}</option>)}</select></Field>
      <Field label="Temporary password" hint="The user must change it at first sign-in."><input type="password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} required autoComplete="new-password" /></Field>
      <div className="muted small span2"><b>viewer</b> reads everything except backups · <b>operator</b> manages records and deploys templates · <b>admin</b> also deletes, sends raw CLI and manages users.</div>
    </FormModal>
  );
}

function Reset({ user, onClose, onSaved }: { user: User; onClose: () => void; onSaved: () => void }) {
  const [pw, setPw] = useState("");
  return (
    <FormModal title={`Reset password for ${user.username}`} onClose={onClose} submitLabel="Reset" onSubmit={async () => { await patch(`/users/${user.id}`, { new_password: pw }); onSaved(); }}>
      <Field label="New temporary password" hint="All of this user's sessions are signed out; they must choose a new password."><input type="password" value={pw} onChange={(e) => setPw(e.target.value)} required autoComplete="new-password" autoFocus /></Field>
    </FormModal>
  );
}
