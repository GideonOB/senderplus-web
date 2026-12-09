import { useState } from "react";
import { useDeliveryRequest } from "../hooks/useDeliveryRequest";
import { Pages, RequestError } from "./CustomerLayout";
import { BUSINESS_PARTIES, CONTENTS, PURPOSES, REGIONS, ROLES, SERVICES, SIZES, businessSide } from "../booking";
import { formatGhs } from "../deliveryDisplay";

export function Choices({ name, question, choices, value, update, error, hint }) {
  return <fieldset className="choice-group" aria-describedby={[hint && `${name}-hint`, error && `${name}-error`].filter(Boolean).join(" ") || undefined}>
    <legend>{question}</legend>
    {hint && <p id={`${name}-hint`} className="field-note">{hint}</p>}
    <div className="choice-row">{Object.entries(choices).map(([key, label]) => <label key={key}>
      <input type="radio" name={name} value={key} checked={value === key} required
        aria-invalid={Boolean(error)} onChange={() => update(name, key)} /><span>{label}</span>
    </label>)}</div>
    {error && <p className="field-error" id={`${name}-error`}>{String(error)}</p>}
  </fieldset>;
}

function SavedPicker({ label, resource, describe, pick }) {
  const [show, setShow] = useState(false);
  const [page, setPage] = useState(1);
  const { result, retry } = useDeliveryRequest(show ? `/${resource}?page=${page}` : null);
  const rows = result?.data?.results;
  return <div className="saved-picker">
    <button type="button" className="text-link" aria-expanded={show} onClick={() => setShow(!show)}>{label}</button>
    {show && <div className="picker-options">
      {!result && <p role="status">Loading saved details…</p>}
      {result && !rows && <RequestError retry={retry}>Could not load saved details. You can enter them below.</RequestError>}
      {rows?.length === 0 && <p>No saved details yet. You can enter them below.</p>}
      {rows?.length > 0 && <ul>{rows.map(row => <li key={row.id}>
        <button type="button" onClick={() => { pick(row); setShow(false); }}>{describe(row)}</button>
      </li>)}</ul>}
      <Pages data={result?.data} page={page} change={setPage} />
    </div>}
  </div>;
}

const regions = Object.fromEntries(REGIONS.map(region => [region, region]));

export function ContactFields({ side, data, field, change, applyAddress, applyBusiness, errors }) {
  const pickup = side === "sender";
  const place = pickup ? "pickup" : "delivery";
  const business = businessSide(data, side);
  const name = `${side}_business_name`;
  const reference = `${side}_business_profile`;
  const save = `save_${side}_business`;
  return <section className="workspace-panel booking-section" id={place} aria-labelledby={`${place}-title`}>
    <p className="section-label">{pickup ? "Pickup" : "Delivery"}</p>
    <h2 id={`${place}-title`}>{pickup ? "Where should we collect your package?" : "Where should we deliver it?"}</h2>
    <SavedPicker label={`Choose saved ${place} address`} resource="addresses" pick={row => applyAddress(side, row)}
      describe={row => `${row.label}${row.is_default ? " · Default" : ""} · ${row.address}`} />
    <div className="field-grid">
      {field(`${side}_address`, "Address or location name", { required: true, placeholder: pickup ? "e.g. Adum Market, shop 12" : "e.g. Unity Hall, main entrance" })}
      {field(`${place}_area`, pickup ? "Pickup town or area" : "Delivery town or area", { required: true, maxLength: 120 })}
    </div>
    <div className="contact-block">
      <h3>{pickup ? "Collection contact" : "Delivery contact"}</h3>
      <p className="field-note">{pickup ? "Who will be there to hand over the package?" : "Who can receive the package at this location?"}</p>
      {business && <div className="business-contact">
        {field(name, "Business or trading name", { required: true,
          ...(errors[reference] && { "aria-invalid": true, "aria-describedby": `${reference}-error` }),
        })}
        <SavedPicker label="Use a business from my profile" resource="business-profiles" pick={row => applyBusiness(side, row)}
          describe={row => [row.name, row.address, row.town].filter(Boolean).join(" · ")} />
        {data[reference] ? <div>Using a saved business. <button type="button" className="text-link" onClick={() => change(reference, "")}>Use name only</button></div>
          : <label className="opt-in"><input name={save} type="checkbox" checked={Boolean(data[save])} onChange={event => change(save, event.target.checked)} />
            <span>I own or represent this business. Save its name and location to my profile.</span></label>}
        {errors[reference] && <p id={`${reference}-error`} className="field-error" role="alert">{String(errors[reference])}</p>}
        {errors[save] && <p className="field-error" role="alert">{String(errors[save])}</p>}
      </div>}
      <div className="field-grid">
        {field(`${side}_name`, pickup ? "Pickup contact name" : "Delivery contact name", { required: true })}
        {field(`${side}_phone`, pickup ? "Ghana pickup phone" : "Ghana delivery phone", {
          required: true, type: "tel", maxLength: 50, placeholder: "0241234567 or +233241234567",
        })}
      </div>
    </div>
    <details className="optional-details"><summary>Region, landmarks and other details <small>Optional</small></summary>
      <div className="field-grid">
        {field(`${place}_region`, "Region", { choices: regions })}
        {field(`${place}_gps`, "GhanaPostGPS", { maxLength: 40 })}
        {field(`${side}_email`, "Contact email", { type: "email", maxLength: 254 })}
        {field(`${place}_instructions`, "Landmark or instructions", { multiline: true, maxLength: 500,
          placeholder: "A hall, bus operator, reference or arrival information" })}
      </div>
    </details>
  </section>;
}

export function BookingReview({ data, children }) {
  const legacy = data.service !== "general";
  const about = [
    ["Your role", ROLES[data.booking_role]], ["Delivery purpose", PURPOSES[data.purpose]],
    ["Business party", BUSINESS_PARTIES[data.business_party]], ["Original service", legacy && SERVICES[data.service]],
  ];
  function contact(side, place) {
    return [
      ["Location", [data[`${side}_address`], data[`${place}_area`], data[`${place}_region`]].filter(Boolean).join(", ")],
      ["Business or trading name", data[`${side}_business_name`]],
      ["Business profile", data[`save_${side}_business`] ? "Save name and location to my profile" : data[`${side}_business_profile`] && "Using my saved business"],
      ["Contact person", data[`${side}_name`]], ["Phone", data[`${side}_phone`]], ["Email", data[`${side}_email`]],
      ["GhanaPostGPS", data[`${place}_gps`]], ["Landmark or instructions", data[`${place}_instructions`]],
    ];
  }
  const groups = [
    ["About this delivery", about],
    ["Pickup", [...contact("sender", "pickup"), ["Transport operator", data.transport_operator], ["Reference", data.parcel_reference], ["Expected arrival", data.expected_arrival]]],
    ["Delivery", [...contact("recipient", "delivery"), ["Campus", data.campus], ["Hall", data.hall]]],
    ["Package", [["Contents", data.package_name], ["Category", CONTENTS[data.package_type]], ["Packed size", SIZES[data.packed_size]],
      ["Number of parcels", data.parcel_count], ["Total packed weight", data.weight_known === "true" ? `${data.weight} kg` : "Unknown"],
      ["Estimated total contents value", formatGhs(data.value)], ["Parcel notes", data.description],
      ["Dimensions", data.dimensions], ["Handling or loading", data.handling]]],
  ];
  return <div className="review-grid">{groups.map(([title, rows]) => <section className="workspace-panel booking-section" key={title}>
    <h2>{title}</h2><dl className="review-fields">{rows.filter(([, value]) => value).map(([label, value]) =>
      <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
    {title === "Package" && <><p className="field-note">Contents value is separate from the delivery charge.</p>{children}</>}
  </section>)}</div>;
}
