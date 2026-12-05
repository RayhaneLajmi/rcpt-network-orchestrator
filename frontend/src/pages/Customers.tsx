import { useState } from "react";
import { Customer, del, get, post, put } from "../api";
import { useAuth } from "../auth";
import { Alert, confirmDelete, Field, FormModal, Page, Table, useLoad } from "../ui";

export default function Customers() {
  const { can } = useAuth();
  const { data, error, reload } = useLoad(() => get<Customer[]>("/customers"));
  const [editing, setEditing] = useState<Partial<Customer> | null>(null);
  const [err, setErr] = useState("");

  return (
    <Page title="Customers" actions={can("operator") && <button className="primary" onClick={() => setEditing({})}>Add customer</button>}>
      <Alert>{error || err}</Alert>
      <Table rows={data ?? []} cols={[
        { head: "Name", cell: (c) => c.name },
        { head: "Company", cell: (c) => c.company || "—" },
        { head: "Email", cell: (c) => c.email || "—" },
        { head: "", className: "actions", cell: (c) => (
          <>
            {can("operator") && <button className="ghost" onClick={() => setEditing(c)}>Edit</button>}
            {can("admin") && <button className="danger" onClick={() => confirmDelete(`customer ${c.name} and all its devices and tickets`, () => del(`/customers/${c.id}`), reload, setErr)}>Delete</button>}
          </>
        ) },
      ]} />
      {editing && <CustomerForm initial={editing} onClose={() => setEditing(null)} onSaved={reload} />}
    </Page>
  );
}

function CustomerForm({ initial, onClose, onSaved }: { initial: Partial<Customer>; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({ name: initial.name ?? "", company: initial.company ?? "", email: initial.email ?? "" });
  return (
    <FormModal title={initial.id ? "Edit customer" : "Add customer"} onClose={onClose} onSubmit={async () => {
      initial.id ? await put(`/customers/${initial.id}`, f) : await post("/customers", f);
      onSaved();
    }}>
      <Field label="Name"><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required autoFocus /></Field>
      <Field label="Company"><input value={f.company} onChange={(e) => setF({ ...f, company: e.target.value })} /></Field>
      <Field label="Email"><input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
    </FormModal>
  );
}
