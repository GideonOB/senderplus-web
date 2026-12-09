import { useId, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import CustomerLayout, { Pages, RequestError } from "../components/CustomerLayout";
import { useDeliveryRequest } from "../hooks/useDeliveryRequest";
import { useCustomerMutation } from "../hooks/useCustomerMutation";
import { REGIONS } from "../booking";

const ADDRESS_FIELDS = [
  ["label", "Label (e.g. Home or Shop)", 80, true],
  ["contact_name", "Contact name", 255, true],
  ["phone", "Ghana contact phone", 40, true],
  ["address", "Physical address or location", 255, true],
  ["town", "Town or area", 120, true],
  ["ghana_post_gps", "GhanaPostGPS (optional)", 40],
  ["campus", "Campus (optional)", 255],
  ["hall", "Hall (optional)", 255],
  ["instructions", "Landmarks or instructions (optional)", 500],
];

export function AddressEditor({ initial = {}, source, onSaved, onCancel }) {
  const { send, busy, error, fields } = useCustomerMutation();
  const [values, setValues] = useState(initial);
  const fieldId = useId();
  const change = (name, value) => setValues(previous => ({ ...previous, [name]: value }));
  function submit(event) {
    event.preventDefault();
    const data = Object.fromEntries(ADDRESS_FIELDS.map(([field]) => [field, values[field] || ""]));
    send(initial.id ? `/addresses/${initial.id}` : "/addresses", {
      method: initial.id ? "PATCH" : "POST",
      data: { ...data, region: values.region, is_default: Boolean(values.is_default), ...source },
      done: onSaved,
    });
  }

  return <form className="space-y-4 rounded-lg border p-3 sm:p-5" onSubmit={submit}>
    {error && <RequestError>{error}</RequestError>}
    <fieldset disabled={busy} className="grid gap-3 sm:grid-cols-2">
      {ADDRESS_FIELDS.map(([name, label, maxLength, required]) => <label className="min-w-0" key={name}>
        <span className="plush-label">{label}</span>
        <input className="auth-input" type={name === "phone" ? "tel" : "text"} required={required} maxLength={maxLength}
          value={values[name] || ""} aria-invalid={Boolean(fields[name])} aria-describedby={fields[name] ? `${fieldId}-${name}-error` : undefined}
          onChange={event => change(name, event.target.value)} />
        {fields[name] && <span id={`${fieldId}-${name}-error`} role="alert" className="customer-error block">{String(fields[name])}</span>}
      </label>)}
      <label><span className="plush-label">Region (optional)</span>
        <select className="auth-input" value={values.region || ""} onChange={event => change("region", event.target.value)}>
          <option value="">Choose region</option>
          {REGIONS.map(region => <option key={region}>{region}</option>)}
        </select>
      </label>
      <label className="flex min-h-11 items-center gap-2">
        <input type="checkbox" checked={Boolean(values.is_default)} onChange={event => change("is_default", event.target.checked)} />
        Make this my default address
      </label>
    </fieldset>
    <div className="flex flex-wrap gap-2">
      <button type="submit" className="auth-button" disabled={busy}>{busy ? "Saving…" : "Save address"}</button>
      <button type="button" className="plush-nav-link" disabled={busy} onClick={onCancel}>Cancel</button>
    </div>
  </form>;
}

export function BookingAddressSaves({ delivery }) {
  const [selected, setSelected] = useState({});
  const [saved, setSaved] = useState({});
  return <section className="space-y-3 print:hidden">
    <h2 className="text-xl font-semibold">Save addresses for another booking</h2>
    {["pickup", "delivery"].map(side => {
      const pickup = side === "pickup";
      const prefix = pickup ? "sender" : "recipient";
      const suggested = (pickup && delivery.booking_role === "sender") || (!pickup && delivery.booking_role === "recipient");
      return <div key={side} className="space-y-2">
        {saved[side] ? <p role="status">{pickup ? "Pickup" : "Delivery"} address saved. <Link className="underline" to="/addresses">My addresses</Link></p> : <>
          <label className="flex min-h-11 flex-wrap items-center gap-2">
            <input type="checkbox" checked={Boolean(selected[side])} onChange={event => setSelected(previous => ({ ...previous, [side]: event.target.checked }))} />
            Save {side} address {suggested && <small>(suggested for your booking role)</small>}
          </label>
          {selected[side] && <AddressEditor
            initial={{
              contact_name: delivery[`${prefix}_name`], phone: delivery[`${prefix}_phone`], address: delivery[`${prefix}_address`],
              town: delivery[`${side}_area`], region: delivery[`${side}_region`], ghana_post_gps: delivery[`${side}_gps`],
              instructions: delivery[`${side}_instructions`], campus: pickup ? "" : delivery.campus, hall: pickup ? "" : delivery.hall,
            }}
            source={{ booking_code: delivery.tracking_id, booking_side: side }}
            onSaved={() => setSaved(previous => ({ ...previous, [side]: true }))}
            onCancel={() => setSelected(previous => ({ ...previous, [side]: false }))}
          />}
        </>}
      </div>;
    })}
  </section>;
}

export default function AddressesPage() {
  const [params, setParams] = useSearchParams();
  const page = Math.max(1, Number(params.get("page")) || 1);
  const { result, retry } = useDeliveryRequest(`/addresses?page=${page}`);
  const [editor, setEditor] = useState(null);
  const [removing, setRemoving] = useState(null);
  const { send, busy, error } = useCustomerMutation();
  const go = (page) => setParams(page > 1 ? { page: String(page) } : {});
  const rows = result?.data?.results;
  return <CustomerLayout>
    <h1 className="text-3xl font-bold">My addresses</h1>
    <p>Save contacts and locations to reuse when booking. Your default is shown first in the booking form.</p>
    <button type="button" className="auth-button" onClick={() => setEditor({})}>Add address</button>
    {editor && <AddressEditor key={editor.id || "new"} initial={editor} onCancel={() => setEditor(null)}
      onSaved={() => { setEditor(null); go(1); retry(); }} />}
    {!result && <p role="status">Loading addresses…</p>}
    {result && !rows && <RequestError retry={retry}>Could not load addresses. <button onClick={() => go(1)}>First page</button></RequestError>}
    {rows?.length === 0 && <p>You don’t have any saved addresses yet.</p>}
    {error && <RequestError>{error}</RequestError>}
    {rows?.length > 0 && <ul className="divide-y">{rows.map(address => <li key={address.id} className="space-y-1 break-words py-3">
      <h2 className="font-semibold">{address.label}{address.is_default && " · Default"}</h2>
      <p>{[address.address, address.town, address.region].filter(Boolean).join(", ")}</p>
      <p>{address.contact_name} · {address.phone}</p>
      {removing === address.id ? <div className="flex flex-wrap items-center gap-2">
        <span>Delete this saved address?</span>
        <button type="button" className="plush-nav-link" disabled={busy} onClick={() => send(`/addresses/${address.id}`, {
          method: "DELETE", done: () => { setRemoving(null); if (rows.length === 1) go(1); retry(); },
        })}>Delete address</button>
        <button type="button" className="plush-nav-link" onClick={() => setRemoving(null)}>Cancel</button>
      </div> : <div className="flex gap-2">
        <button type="button" className="plush-nav-link" onClick={() => setEditor(address)}>Edit {address.label}</button>
        <button type="button" className="plush-nav-link" onClick={() => setRemoving(address.id)}>Delete {address.label}</button>
      </div>}
    </li>)}</ul>}
    <Pages data={result?.data} page={page} change={go} />
  </CustomerLayout>;
}
