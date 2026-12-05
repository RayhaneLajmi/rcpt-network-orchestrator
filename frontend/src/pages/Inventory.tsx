import { useState } from "react";
import { del, get, Item, post, put } from "../api";
import { useAuth } from "../auth";
import { Alert, Badge, confirmDelete, Field, FormModal, Page, statusTone, Table, useLoad } from "../ui";

const STATUSES = ["In Stock", "Assigned", "Decommissioned"];

export default function Inventory() {
  const { can } = useAuth();
  const { data, error, reload } = useLoad(() => get<Item[]>("/inventory"));
  const [editing, setEditing] = useState<Partial<Item> | null>(null);
  const [err, setErr] = useState("");

  return (
    <Page title="Inventory" actions={can("operator") && <button className="primary" onClick={() => setEditing({})}>Add item</button>}>
      <Alert>{error || err}</Alert>
      <Table rows={data ?? []} cols={[
        { head: "Serial", cell: (i) => <code>{i.serial_number}</code> },
        { head: "Model", cell: (i) => i.model_name },
        { head: "Vendor", cell: (i) => i.vendor },
        { head: "Status", cell: (i) => <Badge tone={statusTone(i.status)}>{i.status}</Badge> },
        { head: "", className: "actions", cell: (i) => (
          <>
            {can("operator") && <button className="ghost" onClick={() => setEditing(i)}>Edit</button>}
            {can("admin") && <button className="danger" onClick={() => confirmDelete(`item ${i.serial_number}`, () => del(`/inventory/${i.id}`), reload, setErr)}>Delete</button>}
          </>
        ) },
      ]} />
      {editing && <ItemForm initial={editing} onClose={() => setEditing(null)} onSaved={reload} />}
    </Page>
  );
}

function ItemForm({ initial, onClose, onSaved }: { initial: Partial<Item>; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({ serial_number: initial.serial_number ?? "", model_name: initial.model_name ?? "", vendor: initial.vendor ?? "", status: initial.status ?? "In Stock" });
  return (
    <FormModal title={initial.id ? "Edit item" : "Add item"} onClose={onClose} onSubmit={async () => {
      initial.id ? await put(`/inventory/${initial.id}`, f) : await post("/inventory", f);
      onSaved();
    }}>
      <Field label="Serial number"><input value={f.serial_number} onChange={(e) => setF({ ...f, serial_number: e.target.value })} required autoFocus /></Field>
      <Field label="Model"><input value={f.model_name} onChange={(e) => setF({ ...f, model_name: e.target.value })} required /></Field>
      <Field label="Vendor"><input value={f.vendor} onChange={(e) => setF({ ...f, vendor: e.target.value })} required /></Field>
      <Field label="Status"><select value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>{STATUSES.map((s) => <option key={s}>{s}</option>)}</select></Field>
    </FormModal>
  );
}
