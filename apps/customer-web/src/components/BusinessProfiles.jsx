import { useState } from "react";
import { Pages, RequestError } from "./CustomerLayout";
import { useCustomerMutation } from "../hooks/useCustomerMutation";
import { useDeliveryRequest } from "../hooks/useDeliveryRequest";

function BusinessEditor({ business, cancel, saved }) {
  const [values, setValues] = useState({ name: "", address: "", town: "", ...business });
  const { send, busy, error, fields } = useCustomerMutation();
  function submit(event) {
    event.preventDefault();
    const { name, address, town } = values;
    send(business.id ? `/business-profiles/${business.id}` : "/business-profiles", {
      method: business.id ? "PATCH" : "POST", data: { name, address, town }, done: saved,
    });
  }
  return <form className="business-editor" onSubmit={submit}>
    <fieldset disabled={busy} className="field-grid">
      {[["name", "Business or trading name"], ["address", "Address or location name (optional)"], ["town", "Town or area (optional)"]].map(([name, label]) =>
        <label key={name}><span className="plush-label">{label}</span>
          <input required={name === "name"} maxLength={name === "town" ? 120 : 255} className="auth-input" value={values[name]}
            aria-invalid={Boolean(fields[name])} aria-describedby={fields[name] ? `business-${name}-error` : undefined}
            onChange={event => setValues({ ...values, [name]: event.target.value })} />
          {fields[name] && <span className="field-error" id={`business-${name}-error`}>{String(fields[name])}</span>}
        </label>)}
    </fieldset>
    {error && <RequestError>{error}</RequestError>}
    <div className="card-links"><button type="submit" className="primary-action" disabled={busy}>{busy ? "Saving…" : "Save my business"}</button>
      <button type="button" className="secondary-action" disabled={busy} onClick={cancel}>Cancel</button></div>
  </form>;
}

export default function BusinessProfiles() {
  const [page, setPage] = useState(1);
  const { result, retry } = useDeliveryRequest(`/business-profiles?page=${page}`);
  const [editor, setEditor] = useState(null);
  const [removing, setRemoving] = useState(null);
  const [notice, setNotice] = useState("");
  const { send, busy, error } = useCustomerMutation();
  const rows = result?.data?.results;
  function finish(message) {
    setNotice(message);
    setEditor(null);
    setRemoving(null);
    setPage(1);
    retry();
  }
  return <section className="workspace-panel booking-section" aria-labelledby="business-profiles-title">
    <h2 id="business-profiles-title">Do you own or represent a business?</h2>
    <p>Save a business name and location to use again. You can still book personal deliveries.</p>
    {notice && <p role="status">{notice}</p>}
    {!result && <p role="status">Loading saved businesses…</p>}
    {result && !rows && <RequestError retry={retry}>Could not load your saved businesses.</RequestError>}
    {rows?.length > 0 && <ul className="profile-businesses">{rows.map(row => <li key={row.id}>
      <strong>{row.name}</strong><p>{[row.address, row.town].filter(Boolean).join(", ")}</p>
      {removing === row.id ? <div className="card-links"><span>Remove this saved business?</span>
        <button type="button" className="text-link" disabled={busy} onClick={() => send(`/business-profiles/${row.id}`, {
          method: "DELETE", done: () => finish("Business removed from your profile."),
        })}>Confirm removal</button>
        <button type="button" className="text-link" disabled={busy} onClick={() => setRemoving(null)}>Cancel</button>
      </div> : <div className="card-links">
        <button type="button" className="text-link" onClick={() => { setNotice(""); setRemoving(null); setEditor(row); }}>Edit {row.name}</button>
        <button type="button" className="text-link" onClick={() => { setNotice(""); setEditor(null); setRemoving(row.id); }}>Remove {row.name}</button>
      </div>}
    </li>)}</ul>}
    <Pages data={result?.data} page={page} change={setPage} />
    {error && <RequestError>{error}</RequestError>}
    {editor ? <BusinessEditor key={editor.id || "new"} business={editor} cancel={() => setEditor(null)} saved={() => finish("Business saved to your profile.")} />
      : <button className="secondary-action" type="button" onClick={() => { setNotice(""); setRemoving(null); setEditor({}); }}>Add my business</button>}
  </section>;
}
