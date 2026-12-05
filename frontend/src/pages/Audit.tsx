import { get, Log } from "../api";
import { Alert, Badge, fmtDate, Page, statusTone, Table, useLoad } from "../ui";

export default function Audit() {
  const { data, error } = useLoad(() => get<Log[]>("/audit/deployments"));
  return (
    <Page title="Deployment audit log" actions={<a className="btn ghost" href="/api/audit/deployments.csv" download>Export CSV</a>}>
      <Alert>{error}</Alert>
      <Table rows={data ?? []} empty="No deployments recorded yet." cols={[
        { head: "#", cell: (l) => l.id },
        { head: "When", cell: (l) => fmtDate(l.timestamp) },
        { head: "Target", cell: (l) => <>{l.target_hostname} <span className="muted">({l.vendor})</span></> },
        { head: "Ticket", cell: (l) => (l.service_order_id ? `#${l.service_order_id}` : "—") },
        { head: "By", cell: (l) => l.performed_by ?? "—" },
        { head: "SHA-256", cell: (l) => <code title={l.sha256_hash}>{l.sha256_hash.slice(0, 16)}…</code> },
        { head: "Status", cell: (l) => <Badge tone={statusTone(l.status)}>{l.status}</Badge> },
      ]} />
    </Page>
  );
}
