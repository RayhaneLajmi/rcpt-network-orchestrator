import { Dashboard as D, get } from "../api";
import { Alert, Badge, fmtDate, Page, statusTone, Table, useLoad } from "../ui";

export default function Dashboard() {
  const { data, error } = useLoad(() => get<D>("/dashboard"));
  if (error) return <Page title="Dashboard"><Alert>{error}</Alert></Page>;
  if (!data) return <Page title="Dashboard"><div className="empty">Loading…</div></Page>;

  const successRate = data.deployments_total ? Math.round(((data.deployments_total - data.deployments_failed) / data.deployments_total) * 100) : null;
  return (
    <Page title="Dashboard">
      <div className="stats">
        <div className="stat"><small>Registered devices</small><strong>{data.devices_total}</strong></div>
        <div className="stat"><small>Devices online</small><strong>{data.devices_online}</strong></div>
        <div className="stat"><small>Devices offline</small><strong>{data.devices_total - data.devices_online}</strong></div>
        <div className="stat"><small>Customers</small><strong>{data.customers_total}</strong></div>
        <div className="stat"><small>Hardware inventory</small><strong>{data.inventory_total}</strong></div>
        <div className="stat"><small>Deployments</small><strong>{data.deployments_total}</strong><em>{successRate === null ? "none yet" : `${successRate}% successful`}</em></div>
        <div className="stat"><small>Config backups</small><strong>{data.snapshots_total}</strong></div>
      </div>
      <h2>Tickets</h2>
      <div className="row wrap">
        {Object.keys(data.orders_by_status).length === 0 && <span className="muted">No tickets yet.</span>}
        {Object.entries(data.orders_by_status).map(([k, v]) => <Badge key={k} tone={statusTone(k)}>{k}: {v}</Badge>)}
      </div>
      <h2>Recent deployments</h2>
      <Table rows={data.recent_deployments} empty="No deployments recorded yet." cols={[
        { head: "When", cell: (l) => fmtDate(l.timestamp) },
        { head: "Target", cell: (l) => l.target_hostname },
        { head: "By", cell: (l) => l.performed_by ?? "—" },
        { head: "Status", cell: (l) => <Badge tone={statusTone(l.status)}>{l.status}</Badge> },
      ]} />
    </Page>
  );
}
