import { useEffect, useState } from "react";
import { Customer, del, Device, get, Order, patch, post } from "../api";
import { IpamResult, ipamNote } from "../ipam";
import { useAuth } from "../auth";
import { Alert, Badge, confirmDelete, Field, FormModal, Page, statusTone, Table, useLoad } from "../ui";

const STATUSES = ["Pending", "In Progress", "Deployed", "Completed", "Failed", "Rolled Back", "Cancelled"];

export default function Tickets() {
  const { can } = useAuth();
  const orders = useLoad(() => get<Order[]>("/orders"));
  const customers = useLoad(() => get<Customer[]>("/customers"));
  const devices = useLoad(() => get<Device[]>("/devices"));
  const [editing, setEditing] = useState<Partial<Order> | null>(null);
  const [err, setErr] = useState("");
  const dev = (id: number | null) => devices.data?.find((d) => d.id === id)?.hostname ?? "—";
  const cust = (id: number | null) => customers.data?.find((c) => c.id === id)?.name ?? "—";

  return (
    <Page title="Service tickets" actions={can("operator") && <button className="primary" onClick={() => setEditing({})}>New ticket</button>}>
      <Alert>{orders.error || err}</Alert>
      <Table rows={orders.data ?? []} cols={[
        { head: "#", cell: (o) => o.id },
        { head: "Title", cell: (o) => <><strong>{o.title}</strong><div className="muted small">{o.description}</div></> },
        { head: "Customer", cell: (o) => cust(o.customer_id) },
        { head: "Device", cell: (o) => dev(o.device_id) },
        { head: "Provision", cell: (o) => <code>{o.interface_name} · {o.target_ip}/{o.subnet_mask} · VLAN {o.vlan_id}</code> },
        { head: "Status", cell: (o) => <Badge tone={statusTone(o.status)}>{o.status}</Badge> },
        { head: "", className: "actions", cell: (o) => (
          <>
            {can("operator") && <button className="ghost" onClick={() => setEditing(o)}>Edit</button>}
            {can("admin") && <button className="danger" onClick={() => confirmDelete(`ticket #${o.id}`, () => del(`/orders/${o.id}`), orders.reload, setErr)}>Delete</button>}
          </>
        ) },
      ]} />
      {editing && <TicketForm initial={editing} customers={customers.data ?? []} devices={devices.data ?? []} onClose={() => setEditing(null)} onSaved={orders.reload} />}
    </Page>
  );
}

function TicketForm({ initial, customers, devices, onClose, onSaved }: { initial: Partial<Order>; customers: Customer[]; devices: Device[]; onClose: () => void; onSaved: () => void }) {
  const isEdit = !!initial.id;
  const [f, setF] = useState({
    title: initial.title ?? "", description: initial.description ?? "", customer_id: initial.customer_id ?? ("" as number | ""), device_id: initial.device_id ?? ("" as number | ""),
    status: initial.status ?? "Pending", interface_name: initial.interface_name ?? "GigabitEthernet0/1", target_ip: initial.target_ip ?? "", subnet_mask: initial.subnet_mask ?? "255.255.255.0", vlan_id: initial.vlan_id ?? 100, vlan_name: initial.vlan_name ?? "CLIENT_VLAN",
  });
  const [note, setNote] = useState("");
  const set = (k: string, v: unknown) => setF({ ...f, [k]: v });
  const num = (v: number | "") => (v === "" ? null : Number(v));

  const [autoFilled, setAutoFilled] = useState(false);
  const [checking, setChecking] = useState(false);
  const suggest = async (deviceId: number | "" = f.device_id) => {
    setChecking(true);
    setNote(deviceId !== "" ? "Finding a free IP / VLAN (checking the database, the router and the network)…" : "Finding a free IP / VLAN…");
    try {
      const r = await get<IpamResult>(`/ipam/next${deviceId !== "" ? `?device_id=${deviceId}` : ""}`);
      setF((cur) => {
        const autoName = !cur.vlan_name || cur.vlan_name === "CLIENT_VLAN" || /^CLIENT_VLAN_\d+$/.test(cur.vlan_name);
        return { ...cur, target_ip: r.target_ip, subnet_mask: r.subnet_mask, vlan_id: r.vlan_id, vlan_name: autoName ? `CLIENT_VLAN_${r.vlan_id}` : cur.vlan_name };
      });
      setAutoFilled(true);
      setNote(ipamNote(r));
    } catch (e: any) { setNote(e.message); } finally { setChecking(false); }
  };
  // A new ticket starts with a free IP and VLAN; choosing a router re-checks against that router's live config.
  useEffect(() => { if (!isEdit) suggest(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const pickDevice = (v: number | "") => {
    setF((cur) => ({ ...cur, device_id: v }));
    if (!isEdit && autoFilled) suggest(v);
  };
  const setManual = (k: string, v: unknown) => { setAutoFilled(false); set(k, v); };

  return (
    <FormModal title={isEdit ? `Edit ticket #${initial.id}` : "New ticket"} onClose={onClose} onSubmit={async () => {
      if (isEdit) await patch(`/orders/${initial.id}`, { title: f.title, description: f.description, customer_id: num(f.customer_id), device_id: num(f.device_id), status: f.status });
      else await post("/orders", { title: f.title, description: f.description, customer_id: num(f.customer_id), device_id: num(f.device_id), interface_name: f.interface_name, target_ip: f.target_ip, subnet_mask: f.subnet_mask, vlan_id: Number(f.vlan_id), vlan_name: f.vlan_name });
      onSaved();
    }}>
      <Field label="Title"><input value={f.title} onChange={(e) => set("title", e.target.value)} required autoFocus /></Field>
      <Field label="Description"><input value={f.description} maxLength={240} onChange={(e) => set("description", e.target.value)} /></Field>
      <Field label="Customer"><select value={f.customer_id} onChange={(e) => set("customer_id", e.target.value === "" ? "" : Number(e.target.value))}><option value="">— none —</option>{customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
      <Field label="Target device"><select value={f.device_id} onChange={(e) => pickDevice(e.target.value === "" ? "" : Number(e.target.value))}><option value="">— unassigned —</option>{devices.map((d) => <option key={d.id} value={d.id}>{d.hostname}</option>)}</select></Field>
      {isEdit
        ? <Field label="Status"><select value={f.status} onChange={(e) => set("status", e.target.value)}>{STATUSES.map((s) => <option key={s}>{s}</option>)}</select></Field>
        : <>
            <Field label="Interface" hint="e.g. GigabitEthernet0/1, Ethernet1, ge-0/0/1, ether1, eth0"><input value={f.interface_name} onChange={(e) => set("interface_name", e.target.value)} required autoCapitalize="none" /></Field>
            <Field label="IP address"><input value={f.target_ip} onChange={(e) => setManual("target_ip", e.target.value)} required placeholder="172.16.100.10" /></Field>
            <Field label="Subnet mask"><input value={f.subnet_mask} onChange={(e) => set("subnet_mask", e.target.value)} required /></Field>
            <Field label="VLAN ID"><input type="number" min={1} max={4094} value={f.vlan_id} onChange={(e) => setManual("vlan_id", Number(e.target.value))} required /></Field>
            <Field label="VLAN name"><input value={f.vlan_name} onChange={(e) => set("vlan_name", e.target.value)} required /></Field>
            <div className="field"><span>&nbsp;</span><button type="button" className="ghost" onClick={() => suggest()} disabled={checking}>{checking ? "Checking…" : "Suggest free IP / VLAN"}</button></div>
          </>}
      {note && <div className="muted small span2">{note}</div>}
      {isEdit && <div className="muted small span2">Provisioning parameters are fixed once a ticket exists; create a new ticket to change them.</div>}
    </FormModal>
  );
}
