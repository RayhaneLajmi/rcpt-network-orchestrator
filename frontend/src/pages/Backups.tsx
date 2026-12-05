import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Device, get, Snapshot } from "../api";
import { Alert, Field, fmtDate, Page, useLoad } from "../ui";

export default function Backups() {
  const [params, setParams] = useSearchParams();
  const deviceId = params.get("device") ?? "";
  const devices = useLoad(() => get<Device[]>("/devices"));
  const snaps = useLoad(() => get<Snapshot[]>(`/snapshots${deviceId ? `?device_id=${deviceId}` : ""}`), [deviceId]);
  const [selected, setSelected] = useState<number | null>(null);
  const [config, setConfig] = useState<{ text: string; hash: string } | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => { setSelected(snaps.data?.[0]?.id ?? null); }, [snaps.data]);
  useEffect(() => {
    if (selected === null) { setConfig(null); return; }
    let stale = false; // ignore a slow response for a snapshot that is no longer selected
    get<{ config_text: string; sha256_hash: string }>(`/snapshots/${selected}`)
      .then((r) => { if (!stale) { setConfig({ text: r.config_text, hash: r.sha256_hash }); setErr(""); } })
      .catch((e) => { if (!stale) setErr(e.message); });
    return () => { stale = true; };
  }, [selected]);

  const current = snaps.data?.find((s) => s.id === selected);
  const download = () => {
    if (!config || !current) return;
    const url = URL.createObjectURL(new Blob([config.text], { type: "text/plain" }));
    const a = document.createElement("a");
    a.href = url; a.download = `${current.target_hostname}-${current.id}.cfg`;
    // Firefox needs the link in the document, and revoking immediately can cancel the download in Safari/Firefox.
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  };

  return (
    <Page title="Pre-change config backups" actions={config && <button className="ghost" onClick={download}>Download .cfg</button>}>
      <Alert>{snaps.error || devices.error || err}</Alert>
      <div className="form-grid">
        <Field label="Device">
          <select value={deviceId} onChange={(e) => setParams(e.target.value ? { device: e.target.value } : {})}>
            <option value="">All devices</option>
            {(devices.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.hostname}</option>)}
          </select>
        </Field>
        <Field label="Snapshot">
          <select value={selected ?? ""} onChange={(e) => setSelected(Number(e.target.value))} disabled={!snaps.data?.length}>
            {!snaps.data?.length && <option value="">No snapshots</option>}
            {(snaps.data ?? []).map((s) => <option key={s.id} value={s.id}>#{s.id} · {s.target_hostname} · {fmtDate(s.created_at)}</option>)}
          </select>
        </Field>
      </div>
      {!snaps.loading && !snaps.data?.length && <div className="empty" style={{ marginTop: 16 }}>No backups yet. A snapshot is saved automatically before every live deployment.</div>}
      {config && current && (
        <>
          <p className="muted small">SHA-256: <code>{config.hash}</code></p>
          <pre className="code">{config.text}</pre>
        </>
      )}
    </Page>
  );
}
