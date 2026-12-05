import { FormEvent, ReactNode, useCallback, useEffect, useRef, useState } from "react";

export function useLoad<T>(loader: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const reload = useCallback(async () => {
    setLoading(true);
    try { setData(await loader()); setError(""); } catch (e: any) { setError(e.message); } finally { setLoading(false); }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => { reload(); }, [reload]);
  return { data, error, loading, reload };
}

export function Page({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <section>
      <header className="page-head"><h1>{title}</h1>{actions && <div className="row wrap page-actions">{actions}</div>}</header>
      {children}
    </section>
  );
}

export function Alert({ kind = "error", children }: { kind?: "error" | "ok" | "info"; children: ReactNode }) {
  return children ? <div className={`alert ${kind}`} role={kind === "error" ? "alert" : "status"}>{children}</div> : null;
}

export function Badge({ tone, children }: { tone?: "ok" | "bad" | "warn" | "info" | "muted"; children: ReactNode }) {
  return <span className={`badge ${tone ?? "muted"}`}>{children}</span>;
}

export const statusTone = (s: string) =>
  /success|deployed|completed|online|in stock|assigned/i.test(s) ? "ok" :
  /fail|rollback|offline|decommission/i.test(s) ? "bad" :
  /progress|pending/i.test(s) ? "warn" : "muted";

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose]);
  return (
    <div className="overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={title}>
        <header><h2>{title}</h2><button className="icon" onClick={onClose} aria-label="Close">×</button></header>
        {children}
      </div>
    </div>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return <label className="field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>;
}

export function FormModal({ title, onClose, onSubmit, children, submitLabel = "Save" }: {
  title: string; onClose: () => void; onSubmit: () => Promise<void>; children: ReactNode; submitLabel?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const errRef = useRef<HTMLDivElement>(null);
  // Bring the error into view: on a phone the form is taller than the screen and the user is at the Save button.
  useEffect(() => { if (err) errRef.current?.scrollIntoView({ behavior: "smooth", block: "center" }); }, [err]);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try { await onSubmit(); onClose(); } catch (ex: any) { setErr(ex.message); } finally { setBusy(false); }
  };
  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="form-grid">{children}</div>
        <div ref={errRef}><Alert>{err}</Alert></div>
        <footer><button type="button" className="ghost" onClick={onClose}>Cancel</button><button className="primary" disabled={busy}>{busy ? "Saving…" : submitLabel}</button></footer>
      </form>
    </Modal>
  );
}

export function Table<T extends { id: number }>({ rows, cols, empty = "Nothing here yet." }: {
  rows: T[]; cols: { head: string; cell: (r: T) => ReactNode; className?: string }[]; empty?: string;
}) {
  if (!rows.length) return <div className="empty">{empty}</div>;
  return (
    <div className="table-wrap">
      <table>
        <thead><tr>{cols.map((c) => <th key={c.head} className={c.className}>{c.head}</th>)}</tr></thead>
        <tbody>{rows.map((r) => <tr key={r.id}>{cols.map((c) => <td key={c.head} className={c.className} data-label={c.head}>{c.cell(r)}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

export async function confirmDelete(what: string, action: () => Promise<unknown>, after: () => void, onError: (m: string) => void) {
  if (!window.confirm(`Delete ${what}? This cannot be undone.`)) return;
  try { await action(); after(); } catch (e: any) { onError(e.message); }
}

export const fmtDate = (s: string | null) => (s ? new Date(s + (s.endsWith("Z") ? "" : "Z")).toLocaleString() : "—");
