import { useState } from "react";
import { Link } from "react-router-dom";
import { Customer, del, Device, get, post, put, SerialPort } from "../api";
import { useAuth } from "../auth";
import { Alert, Badge, confirmDelete, Field, FormModal, Modal, Page, Table, useLoad } from "../ui";

const VENDORS = ["cisco_ios", "arista_eos", "juniper_junos", "mikrotik_ros", "frr"];
interface Found { ip_address: string; banner?: string; inferred_vendor?: string; vendor_reason?: string; open_ports?: number[]; transport?: string }

export default function Devices() {
  const { can } = useAuth();
  const devices = useLoad(() => get<Device[]>("/devices"));
  const customers = useLoad(() => get<Customer[]>("/customers"));
  const [editing, setEditing] = useState<Partial<Device> | null>(null);
  const [scan, setScan] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState("");

  const cname = (id: number | null) => customers.data?.find((c) => c.id === id)?.name ?? "—";
  const check = async (id?: number) => {
    setBusy(String(id ?? "all")); setErr("");
    try { await post(id ? `/devices/${id}/check` : "/devices/check-all"); await devices.reload(); }
    catch (e: any) { setErr(e.message); } finally { setBusy(""); }
  };

  return (
    <Page title="Devices" actions={can("operator") && <>
      <button className="ghost" disabled={!!busy} onClick={() => check()}>{busy === "all" ? "Checking…" : "Check all"}</button>
      <button className="ghost" onClick={() => setScan(true)}>Discover</button>
      <button className="primary" onClick={() => setEditing({})}>Add device</button>
    </>}>
      <Alert>{devices.error || err}</Alert>
      <Table rows={devices.data ?? []} cols={[
        { head: "Hostname", cell: (d) => <strong>{d.hostname}</strong> },
        { head: "Address", cell: (d) => <code>{d.ip_address}</code> },
        { head: "Vendor", cell: (d) => d.vendor },
        { head: "Customer", cell: (d) => cname(d.customer_id) },
        { head: "Credentials", cell: (d) => d.has_credentials ? <Badge tone="ok">stored</Badge> : <Badge>none</Badge> },
        { head: "Status", cell: (d) => <Badge tone={d.is_online ? "ok" : "bad"}>{d.is_online ? "online" : "offline"}</Badge> },
        { head: "", className: "actions", cell: (d) => (
          <>
            {can("operator") && <button className="ghost" disabled={!!busy} onClick={() => check(d.id)}>{busy === String(d.id) ? "…" : "Ping"}</button>}
            {can("operator") && <Link className="btn ghost small-btn" to={`/backups?device=${d.id}`}>Backups</Link>}
            {can("operator") && <button className="ghost" onClick={() => setEditing(d)}>Edit</button>}
            {can("admin") && <button className="danger" onClick={() => confirmDelete(`device ${d.hostname}`, () => del(`/devices/${d.id}`), devices.reload, setErr)}>Delete</button>}
          </>
        ) },
      ]} />
      {editing && <DeviceForm initial={editing} customers={customers.data ?? []} onClose={() => setEditing(null)} onSaved={devices.reload} />}
      {scan && <Discover onClose={() => setScan(false)} onPick={(f) => { setScan(false); setEditing({ ip_address: f.ip_address, vendor: f.inferred_vendor && VENDORS.includes(f.inferred_vendor) ? f.inferred_vendor : "cisco_ios", ssh_port: f.ip_address.match(/^(COM|\/dev\/)/i) ? 9600 : null }); }} />}
    </Page>
  );
}

function DeviceForm({ initial, customers, onClose, onSaved }: { initial: Partial<Device>; customers: Customer[]; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({
    hostname: initial.hostname ?? "", ip_address: initial.ip_address ?? "", vendor: initial.vendor ?? "cisco_ios",
    customer_id: initial.customer_id ?? ("" as number | ""), ssh_username: initial.ssh_username ?? "", ssh_port: initial.ssh_port ?? ("" as number | ""), ssh_password: "",
  });
  const set = (k: string, v: unknown) => setF({ ...f, [k]: v });
  return (
    <FormModal title={initial.id ? "Edit device" : "Add device"} onClose={onClose} onSubmit={async () => {
      const body = { ...f, customer_id: f.customer_id === "" ? null : Number(f.customer_id), ssh_port: f.ssh_port === "" ? null : Number(f.ssh_port), ssh_username: f.ssh_username || null, ssh_password: f.ssh_password || null };
      initial.id ? await put(`/devices/${initial.id}`, body) : await post("/devices", body);
      onSaved();
    }}>
      <Field label="Hostname"><input value={f.hostname} onChange={(e) => set("hostname", e.target.value)} required autoFocus /></Field>
      <Field label="Management address" hint="IPv4 or a serial port such as COM3 or /dev/ttyUSB0"><input value={f.ip_address} onChange={(e) => set("ip_address", e.target.value)} required /></Field>
      <Field label="Vendor"><select value={f.vendor} onChange={(e) => set("vendor", e.target.value)}>{VENDORS.map((v) => <option key={v}>{v}</option>)}</select></Field>
      <Field label="Customer"><select value={f.customer_id} onChange={(e) => set("customer_id", e.target.value === "" ? "" : Number(e.target.value))}><option value="">— none —</option>{customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
      <Field label="SSH username"><input value={f.ssh_username} onChange={(e) => set("ssh_username", e.target.value)} autoComplete="off" /></Field>
      <Field label="SSH port / serial baud" hint="Leave blank for 22 (SSH). For a serial console, enter the baud rate, e.g. 9600."><input type="number" min={1} max={65535} value={f.ssh_port} onChange={(e) => set("ssh_port", e.target.value === "" ? "" : Number(e.target.value))} placeholder="22" /></Field>
      <Field label="SSH password" hint={initial.has_credentials ? "Leave blank to keep the stored password. Stored encrypted; never shown again." : "Stored encrypted; never shown again."}><input type="password" value={f.ssh_password} onChange={(e) => set("ssh_password", e.target.value)} autoComplete="new-password" /></Field>
    </FormModal>
  );
}

function Discover({ onClose, onPick }: { onClose: () => void; onPick: (f: Found) => void }) {
  const [cidr, setCidr] = useState("");
  const [found, setFound] = useState<Found[] | null>(null);
  const [serial, setSerial] = useState<SerialPort[] | null>(null);
  const [local, setLocal] = useState<string[]>([]);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");

  const scanNet = async () => {
    setBusy("net"); setErr("");
    try { setFound(await post<Found[]>("/discovery/scan", { cidr: cidr || null })); } catch (e: any) { setErr(e.message); } finally { setBusy(""); }
  };
  const scanSerial = async () => {
    setBusy("serial"); setErr("");
    try { const r = await get<{ subnets: string[]; serial_ports: SerialPort[] }>("/discovery/subnets"); setSerial(r.serial_ports); setLocal(r.subnets); } catch (e: any) { setErr(e.message); } finally { setBusy(""); }
  };
  return (
    <Modal title="Discover devices" onClose={onClose}>
      <Alert>{err}</Alert>
      <div className="row"><input placeholder="CIDR, e.g. 192.168.1.0/24 (blank = default subnet)" value={cidr} onChange={(e) => setCidr(e.target.value)} /><button className="primary" onClick={scanNet} disabled={!!busy}>{busy === "net" ? "Scanning…" : "Scan subnet"}</button></div>
      <div className="row" style={{ marginTop: 8 }}><button className="ghost" onClick={scanSerial} disabled={!!busy}>{busy === "serial" ? "Scanning…" : "Scan COM / USB serial ports"}</button>{local.length > 0 && <span className="muted small">Local subnets: {local.join(", ")}</span>}</div>
      {found && <h2>Network</h2>}
      {found && (found.length === 0 ? <div className="empty">No devices answered on SSH/Telnet/NETCONF ports.</div> :
        <Table rows={found.map((f, i) => ({ ...f, id: i }))} cols={[
          { head: "Address", cell: (f) => <code>{f.ip_address}</code> },
          { head: "Guess", cell: (f) => <span title={f.vendor_reason}>{f.inferred_vendor || "unknown"}{f.vendor_reason && <><br /><small className="muted">{f.vendor_reason}</small></>}</span> },
          { head: "Open ports", cell: (f) => <span className="muted">{(f.open_ports || []).join(", ") || "—"}</span> },
          { head: "Banner", cell: (f) => <span className="muted">{(f.banner || "").slice(0, 40)}</span> },
          { head: "", className: "actions", cell: (f) => <button className="ghost" onClick={() => onPick(f)}>Import</button> },
        ]} />)}
      {serial && <h2>Serial ports</h2>}
      {serial && (serial.length === 0 ? <div className="empty">No serial adapters found on the machine running RCPT.</div> :
        <Table rows={serial.map((p, i) => ({ ...p, id: i }))} cols={[
          { head: "Port", cell: (p) => <code>{p.port}</code> },
          { head: "Adapter", cell: (p) => <span className="muted">{p.description}</span> },
          { head: "", className: "actions", cell: (p) => <button className="ghost" onClick={() => onPick({ ip_address: p.port, transport: "serial" })}>Import</button> },
        ]} />)}
    </Modal>
  );
}
