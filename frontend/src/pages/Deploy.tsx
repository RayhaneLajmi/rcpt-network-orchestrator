import { useMemo, useState } from "react";
import { IpamResult, ipamNote } from "../ipam";
import { Device, get, Order, post } from "../api";
import { useAuth } from "../auth";
import { Alert, Badge, Field, Page, useLoad } from "../ui";

interface Preview { candidate: string; running_available: boolean; running_error: string | null; diff: { op: "same" | "add" | "del"; text: string }[] }
interface Result { success: boolean; rollback_triggered: boolean; log: string; audit_id: number | null }

const TYPES = [["interface", "Interface + VLAN"], ["ospf", "OSPF"], ["bgp", "BGP"]];

export default function Deploy() {
  const { can } = useAuth();
  const devices = useLoad(() => get<Device[]>("/devices"));
  const orders = useLoad(() => get<Order[]>("/orders"));
  const [deviceId, setDeviceId] = useState<number | "">("");
  const [orderId, setOrderId] = useState<number | "">("");
  const [type, setType] = useState("interface");
  const [mode, setMode] = useState<"ticket" | "direct">("ticket");
  const [direct, setDirect] = useState({ interface_name: "GigabitEthernet0/1", target_ip: "", subnet_mask: "255.255.255.0", vlan_id: "100", vlan_name: "", description: "" });
  const [note, setNote] = useState("");
  const [custom, setCustom] = useState("");
  const [extra, setExtra] = useState({ ospf_area: "", local_asn: "", remote_asn: "", neighbor_ip: "" });
  const [cred, setCred] = useState({ username: "", password: "" });
  const [preview, setPreview] = useState<Preview | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState("");

  const device = devices.data?.find((d) => d.id === deviceId);
  const eligible = useMemo(
    () => (orders.data ?? []).filter((o) => ["Pending", "Failed", "Rolled Back"].includes(o.status) && (o.device_id === null || o.device_id === deviceId)),
    [orders.data, deviceId],
  );

  const payload = () => {
    const n = (v: string) => (v === "" ? undefined : Number(v));
    return {
      device_id: deviceId, order_id: type === "custom" || mode === "direct" ? null : orderId === "" ? null : orderId, template_type: type,
      ...(type !== "custom" && mode === "direct" ? {
        interface_name: direct.interface_name, target_ip: direct.target_ip, subnet_mask: direct.subnet_mask,
        vlan_id: n(direct.vlan_id), vlan_name: direct.vlan_name || undefined, description: direct.description || undefined,
      } : {}),
      custom_cli: type === "custom" ? custom : undefined,
      ospf_area: type === "ospf" ? n(extra.ospf_area) : undefined,
      local_asn: type === "bgp" ? n(extra.local_asn) : undefined, remote_asn: type === "bgp" ? n(extra.remote_asn) : undefined,
      neighbor_ip: type === "bgp" ? extra.neighbor_ip || undefined : undefined,
      username: cred.username || undefined, password: cred.password || undefined,
    };
  };
  const ready = deviceId !== "" && (type === "custom" ? custom.trim() : mode === "ticket" ? orderId !== "" : direct.target_ip.trim() && direct.interface_name.trim() && direct.vlan_id);

  const allocate = async () => {
    setNote("");
    try {
      setNote("Finding a free IP / VLAN (checking the database, the router and the network)…");
      const r = await get<IpamResult>(`/ipam/next${deviceId !== "" ? `?device_id=${deviceId}` : ""}`);
      setDirect((cur) => ({ ...cur, target_ip: r.target_ip, subnet_mask: r.subnet_mask, vlan_id: String(r.vlan_id) }));
      setNote(ipamNote(r));
      setPreview(null);
    } catch (e: any) { setErr(e.message); }
  };
  const setD = (k: keyof typeof direct, v: string) => { setDirect({ ...direct, [k]: v }); setPreview(null); };

  const run = async (kind: "preview" | "deploy") => {
    setBusy(kind); setErr(""); setResult(null);
    if (kind === "deploy" && !window.confirm(`Push this configuration to ${device?.hostname}? A snapshot is taken first and rolled back automatically on failure.`)) { setBusy(""); return; }
    try {
      if (kind === "preview") setPreview(await post<Preview>("/deploy/preview", payload()));
      else { setResult(await post<Result>("/deploy", payload())); await orders.reload(); await devices.reload(); }
    } catch (e: any) { setErr(e.message); } finally { setBusy(""); }
  };

  return (
    <Page title="Deploy configuration">
      <Alert>{devices.error || orders.error || err}</Alert>
      <div className="card form-grid">
        <Field label="Target device">
          <select value={deviceId} onChange={(e) => { setDeviceId(e.target.value === "" ? "" : Number(e.target.value)); setOrderId(""); setPreview(null); setResult(null); }}>
            <option value="">Select a device…</option>
            {(devices.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.hostname} ({d.ip_address})</option>)}
          </select>
        </Field>
        <Field label="Template">
          <select value={type} onChange={(e) => { setType(e.target.value); setPreview(null); }}>
            {TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            {can("admin") && <option value="custom">Raw CLI (admin)</option>}
          </select>
        </Field>
        {type !== "custom" && (
          <div className="field span2">
            <span>Source of parameters</span>
            <div className="seg" role="group" aria-label="Parameter source">
              <button type="button" className={mode === "ticket" ? "on" : ""} onClick={() => { setMode("ticket"); setPreview(null); }}>From service ticket</button>
              <button type="button" className={mode === "direct" ? "on" : ""} onClick={() => { setMode("direct"); setPreview(null); }}>Direct provisioning (no ticket)</button>
            </div>
          </div>
        )}
        {type !== "custom" && mode === "ticket" && (
          <Field label="Ticket" hint={eligible.length ? undefined : "No open tickets for this device."}>
            <select value={orderId} onChange={(e) => { setOrderId(e.target.value === "" ? "" : Number(e.target.value)); setPreview(null); }}>
              <option value="">Select a ticket…</option>
              {eligible.map((o) => <option key={o.id} value={o.id}>#{o.id} {o.title}</option>)}
            </select>
          </Field>
        )}
        {type !== "custom" && mode === "direct" && <>
          <Field label="Interface"><input value={direct.interface_name} onChange={(e) => setD("interface_name", e.target.value)} /></Field>
          <Field label="IP address"><input value={direct.target_ip} onChange={(e) => setD("target_ip", e.target.value)} placeholder="172.16.100.10" /></Field>
          <Field label="Subnet mask"><input value={direct.subnet_mask} onChange={(e) => setD("subnet_mask", e.target.value)} /></Field>
          <Field label="VLAN ID"><input type="number" min={1} max={4094} value={direct.vlan_id} onChange={(e) => setD("vlan_id", e.target.value)} /></Field>
          <Field label="VLAN name" hint="Defaults to VLAN_<id>"><input value={direct.vlan_name} onChange={(e) => setD("vlan_name", e.target.value)} /></Field>
          <Field label="Description" hint="Defaults to “Direct Router Provisioning”"><input value={direct.description} maxLength={240} onChange={(e) => setD("description", e.target.value)} /></Field>
          <div className="row span2"><button type="button" className="ghost" onClick={allocate}>Auto-allocate free IP / VLAN</button>{note && <span className="muted small">{note}</span>}</div>
        </>}
        {type === "ospf" && <Field label="OSPF area"><input type="number" min={0} value={extra.ospf_area} placeholder="0" onChange={(e) => setExtra({ ...extra, ospf_area: e.target.value })} /></Field>}
        {type === "bgp" && <>
          <Field label="Local ASN"><input type="number" value={extra.local_asn} onChange={(e) => setExtra({ ...extra, local_asn: e.target.value })} /></Field>
          <Field label="Remote ASN"><input type="number" value={extra.remote_asn} onChange={(e) => setExtra({ ...extra, remote_asn: e.target.value })} /></Field>
          <Field label="Neighbor IP"><input value={extra.neighbor_ip} onChange={(e) => setExtra({ ...extra, neighbor_ip: e.target.value })} /></Field>
        </>}
        {type === "custom" && <label className="field span2"><span>Raw CLI commands</span><textarea rows={8} value={custom} onChange={(e) => { setCustom(e.target.value); setPreview(null); }} spellCheck={false} /></label>}
        <Field label="SSH username override" hint={device?.has_credentials ? "Leave blank to use the device's stored credentials." : "No stored credentials for this device — enter them here (not saved)."}>
          <input value={cred.username} onChange={(e) => setCred({ ...cred, username: e.target.value })} autoComplete="off" />
        </Field>
        <Field label="SSH password override"><input type="password" value={cred.password} onChange={(e) => setCred({ ...cred, password: e.target.value })} autoComplete="new-password" /></Field>
        <div className="row span2">
          <button className="ghost" disabled={!ready || !!busy} onClick={() => run("preview")}>{busy === "preview" ? "Connecting…" : "Preview & diff"}</button>
          <button className="primary" disabled={!ready || !!busy} onClick={() => run("deploy")}>{busy === "deploy" ? "Deploying…" : "Deploy"}</button>
        </div>
      </div>

      {preview && (
        <>
          <h2>Candidate configuration</h2>
          <pre className="code">{preview.candidate}</pre>
          <h2>Diff against running config</h2>
          {preview.running_available
            ? <pre className="code diff">{preview.diff.map((l, i) => <div key={i} className={l.op}>{l.op === "add" ? "+ " : l.op === "del" ? "- " : "  "}{l.text}</div>)}</pre>
            : <Alert kind="info">Could not read the live config, so no diff is available. {preview.running_error}</Alert>}
        </>
      )}

      {result && (
        <>
          <h2>Result <Badge tone={result.success ? "ok" : "bad"}>{result.success ? "SUCCESS" : result.rollback_triggered ? "ROLLED BACK" : "FAILED"}</Badge></h2>
          <pre className="code">{result.log}</pre>
        </>
      )}
    </Page>
  );
}
