import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { apiFetch } from "../api";
import { useAuth } from "../authContext";
import { bookingPhotoIdentity, CONTENTS, readBookingDraft, ROLES, SERVICES, SIZES, storeBookingDraft } from "../booking";
import CustomerLayout, { Pages, RequestError } from "../components/CustomerLayout";
import { useDeliveryRequest } from "../hooks/useDeliveryRequest";
import { REGIONS } from "../booking";
import { formatGhs } from "../deliveryDisplay";
import { ghanaPhone } from "../phones";
import { photoPolicy } from "../photoPolicy";

const SERVICE_FIELDS = ["campus", "hall", "transport_operator", "parcel_reference", "expected_arrival"];

function ContactFields({ side, campus, field, savedAddress }) {
  const pickup = side === "sender";
  return (
    <fieldset className="plush-fieldset">
      <legend className="plush-legend">{pickup ? "Pickup and collection contact" : "Delivery and recipient contact"}</legend>
      {savedAddress}
      <div className="mt-3 grid gap-4 sm:grid-cols-2">
        {field(`${side}_name`, pickup ? "Pickup contact name" : "Recipient name", { required: true })}
        {field(`${side}_phone`, pickup ? "Ghana pickup phone" : "Ghana delivery phone", {
          required: true, type: "tel", placeholder: "0241234567 or +233241234567",
        })}
        {field(`${side}_address`, pickup
          ? (campus ? "Actual collection station or pickup location" : "Actual pickup address")
          : "Actual delivery address or drop-off location", { required: true })}
        {field(pickup ? "pickup_area" : "delivery_area", pickup ? "Pickup town or area" : "Delivery town or area", { required: true })}
        {field(pickup ? "pickup_region" : "delivery_region", pickup ? "Pickup region (optional)" : "Delivery region (optional)", { choices: Object.fromEntries(REGIONS.map(region => [region, region])) })}
        {field(`${side}_email`, pickup ? "Pickup contact email (optional)" : "Recipient email (optional)", { type: "email" })}
        {field(pickup ? "pickup_gps" : "delivery_gps", "GhanaPostGPS (optional)")}
        {field(pickup ? "pickup_instructions" : "delivery_instructions", "Landmark or instructions (optional)", { maxLength: 500 })}
        {!pickup && campus && <>
          {field("campus", "Campus", { required: true })}
          {field("hall", "Hall (if applicable)")}
        </>}
      </div>
    </fieldset>
  );
}

function reviewFields(data) {
  return [
    ["Service", SERVICES[data.service]],
    ["Booking role", ROLES[data.booking_role]],
    ["Pickup location", data.sender_address],
    ["Pickup town or area", data.pickup_area],
    ["Pickup region", data.pickup_region],
    ["Pickup contact", [data.sender_name, data.sender_phone, data.sender_email].filter(Boolean).join(" · ")],
    ["Pickup GhanaPostGPS", data.pickup_gps],
    ["Pickup landmark or instructions", data.pickup_instructions],
    ["Delivery location", data.recipient_address],
    ["Delivery town or area", data.delivery_area],
    ["Delivery region", data.delivery_region],
    ["Delivery contact", [data.recipient_name, data.recipient_phone, data.recipient_email].filter(Boolean).join(" · ")],
    ["Delivery GhanaPostGPS", data.delivery_gps],
    ["Delivery landmark or instructions", data.delivery_instructions],
    ["Campus", data.campus], ["Hall", data.hall],
    ["Transport operator", data.transport_operator], ["Parcel reference", data.parcel_reference],
    ["Expected arrival", data.expected_arrival],
    ["Parcel name", data.package_name], ["Contents", CONTENTS[data.package_type]], ["Packed size", SIZES[data.packed_size]],
    ["Number of parcels", data.parcel_count],
    ["Total packed weight", data.weight_known === "true" ? `${data.weight} kg` : "Unknown"],
    ["Estimated total contents value", formatGhs(data.value)],
    ["Parcel notes", data.description], ["Dimensions", data.dimensions], ["Handling or loading", data.handling],
  ];
}

function SavedAddressPicker({ side, pick }) {
  const [show, setShow] = useState(false);
  const [page, setPage] = useState(1);
  const { result, retry } = useDeliveryRequest(show ? `/addresses?page=${page}` : null);
  return <div className="mt-2 space-y-2">
    <button type="button" className="plush-nav-link" aria-expanded={show} onClick={() => setShow(!show)}>Choose saved {side} address</button>
    {show && <>
      {!result && <p role="status">Loading saved addresses…</p>}
      {result && !result.data?.results && <RequestError retry={retry}>Could not load saved addresses. You can enter details manually.</RequestError>}
      {result?.data?.results.length === 0 && <p>No saved addresses. <Link className="underline" to="/addresses">My addresses</Link></p>}
      {result?.data?.results.length > 0 && <ul className="space-y-2">
        {result.data.results.map(address => <li key={address.id}>
          <button type="button" className="plush-nav-link break-words text-left" onClick={() => { pick(address); setShow(false); }}>
            {address.label}{address.is_default ? " · Default" : ""} · {address.address}
          </button>
        </li>)}
      </ul>}
      <Pages data={result?.data} page={page} change={setPage} />
    </>}
  </div>;
}

function BookingForm({ account, profile, token, expectedUserId }) {
  const navigate = useNavigate();
  const { result: mediaPolicy } = useDeliveryRequest("/media-policy", { publicRequest: true });
  const photos = photoPolicy(mediaPolicy?.data);
  const [loaded] = useState(() => {
    try {
      return { draft: readBookingDraft(localStorage, account) };
    } catch {
      return { storageFailed: true };
    }
  });
  const [draft, setDraft] = useState(() => loaded.draft || { data: {}, hadPhoto: false, pending: null });
  const [saved, setSaved] = useState(loaded.draft ? "restored" : loaded.storageFailed ? "unavailable" : "");
  const [photo, setPhoto] = useState(null);
  const [preview, setPreview] = useState("");
  const [previewFailed, setPreviewFailed] = useState(false);
  const [reviewing, setReviewing] = useState(Boolean(draft.pending));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [errors, setErrors] = useState({});
  const locked = useRef(false);
  const title = useRef(null);
  const active = useRef(false);
  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);
  const { data, pending } = draft;
  const campus = data.service === "bus_to_campus";

  useEffect(() => () => {
    if (preview) URL.revokeObjectURL(preview);
  }, [preview]);

  function save(next) {
    next = { ...next, key: next.key || crypto.randomUUID() };
    setDraft(next);
    try {
      storeBookingDraft(localStorage, account, next);
      setSaved("saved");
    } catch {
      setSaved("unavailable");
    }
  }

  function update(name, value) {
    const next = { ...data, [name]: value };
    if (name === "service" && value !== "bus_to_campus") {
      for (const field of SERVICE_FIELDS) delete next[field];
    }
    if (name === "booking_role" && ["sender", "recipient"].includes(value)) {
      next[`${value}_name`] ||= [profile.first_name, profile.last_name].filter(Boolean).join(" ");
      next[`${value}_email`] ||= profile.email || "";
      next[`${value}_phone`] ||= ghanaPhone(profile.phone_number || "") || "";
    }
    if (name === "weight_known" && value === "false") delete next.weight;
    save({ ...draft, data: next });
    setErrors((previous) => ({ ...previous, [name]: null }));
  }

  function applyAddress(side, address) {
    const prefix = side === "pickup" ? "sender" : "recipient";
    const next = {
      ...data, [`${prefix}_name`]: address.contact_name, [`${prefix}_phone`]: address.phone,
      [`${prefix}_address`]: address.address, [`${prefix}_email`]: "",
      [`${side}_area`]: address.town, [`${side}_region`]: address.region,
      [`${side}_gps`]: address.ghana_post_gps, [`${side}_instructions`]: address.instructions,
    };
    if (side === "delivery" && campus) {
      next.campus = address.campus;
      next.hall = address.hall;
    }
    save({ ...draft, data: next });
    setErrors({});
  }

  function selectPhoto(next) {
    const failure = photos.error(next);
    setErrors((previous) => ({ ...previous, photo: failure || null }));
    if (failure) {
      setPhoto(null);
      setPreview("");
      return;
    }
    setPhoto(next);
    setPreview(next ? URL.createObjectURL(next) : "");
    setPreviewFailed(false);
    if (!pending) save({ ...draft, hadPhoto: Boolean(next) });
  }

  function review(event) {
    event.preventDefault();
    const phoneErrors = {};
    const normalized = { ...data };
    for (const name of ["sender_phone", "recipient_phone"]) {
      normalized[name] = ghanaPhone(data[name] || "");
      if (!normalized[name]) phoneErrors[name] = "Enter a Ghana contact number using 0 or +233.";
    }
    if (errors.photo) phoneErrors.photo = errors.photo;
    else if (draft.hadPhoto && !photo) phoneErrors.photo = "Reselect the photo or remove it before reviewing.";
    if (Object.keys(phoneErrors).length) {
      setErrors(phoneErrors);
      event.currentTarget.elements[Object.keys(phoneErrors)[0]]?.focus();
      return;
    }
    save({ ...draft, data: normalized });
    setErrors({});
    setError("");
    setReviewing(true);
    title.current?.focus();
  }

  function openReceipt(trackingId) {
    if (!/^[a-z0-9_-]{1,32}$/i.test(trackingId || "")) {
      throw new Error("The receipt was missing. Check your booking using the same request.");
    }
    try {
      storeBookingDraft(localStorage, account, null);
    } catch {
      // The original key is still safe to replay if local storage is inaccessible.
    }
    if (active.current) navigate(`/deliveries/${encodeURIComponent(trackingId)}`, { replace: true });
  }

  async function submit() {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    setError("");
    setErrors({});
    let attempt = pending;
    try {
      const request = (method, key, body) => apiFetch("/submit-package", {
        method, body, credentials: "omit", cache: "no-store",
        headers: { "Idempotency-Key": key },
        signal: AbortSignal.timeout(20000),
      }, token, expectedUserId);
      if (attempt) {
        const receipt = await request("GET", attempt.key);
        if (receipt.ok) {
          openReceipt((await receipt.json()).tracking_id);
          return;
        }
        if (receipt.status !== 404) {
          if ([401, 403].includes(receipt.status)) throw new Error("Sign in again to check this booking. Your draft is kept.");
          throw new Error("Could not check for a booking yet. Try again using this request.");
        }
      }

      const identity = await bookingPhotoIdentity(photo);
      if (attempt && (attempt.photo?.name !== identity?.name || attempt.photo?.hash !== identity?.hash)) {
        throw new Error("Reselect the original photo to retry this request. You can also check My deliveries.");
      }
      if (!attempt) {
        attempt = { key: draft.key || crypto.randomUUID(), photo: identity };
        save({ ...draft, pending: attempt });
      }
      const body = new FormData();
      for (const [name, value] of Object.entries(data)) {
        if (value !== "") body.append(name, value);
      }
      if (photo) body.append("photo", photo);
      const response = await request("POST", attempt.key, body);
      const result = await response.json().catch(() => ({}));
      if (response.ok) {
        openReceipt(result.tracking_id);
      } else if (response.status === 413 || (response.status === 400 && Object.keys(result).length)
          || (response.status === 503 && result.code === "photo_storage_unavailable")) {
        save({ ...draft, key: response.status === 503 ? attempt.key : null, pending: null });
        setErrors(response.status === 413 ? { photo: result.detail || "Choose a smaller photo." } : result);
        setReviewing(false);
        setError(response.status === 503
          ? "The photo could not be stored and the booking was not submitted. Retry with your current photo, replace it, or remove it."
          : "Check the highlighted booking details and review again.");
        title.current?.focus();
      } else if ([401, 403].includes(response.status)) {
        throw new Error("Sign in again to retry. Your draft is kept.");
      } else if (response.status === 409) {
        throw new Error("This request key is already in use. Check for the existing booking.");
      } else {
        throw new Error("Booking is unconfirmed. Check or retry this request when the connection is available.");
      }
    } catch (failure) {
      const interrupted = ["TimeoutError", "AbortError", "TypeError"].includes(failure.name);
      setError(interrupted ? "Connection interrupted. Check or retry this same request when you are back online." : failure.message);
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }

  function field(name, label, options = {}) {
    const { choices, ...props } = options;
    const attributes = {
      id: name, name, value: data[name] ?? "", className: "auth-input",
      onChange: (event) => update(name, event.target.value),
      "aria-invalid": Boolean(errors[name]), "aria-describedby": errors[name] ? `${name}-error` : undefined,
      ...props,
    };
    return (
      <div>
        <label htmlFor={name} className="plush-label">{label}</label>
        {choices ? (
          <select {...attributes}>
            <option value="">Choose…</option>
            {Object.entries(choices).map(([key, title]) => <option key={key} value={key}>{title}</option>)}
          </select>
        ) : <input maxLength={255} {...attributes} />}
        {errors[name] && <p id={`${name}-error`} className="text-sm text-rose-700">{String(errors[name])}</p>}
      </div>
    );
  }

  const photoInput = (
    <div className="space-y-2">
      <label htmlFor="photo" className="plush-label">{photo ? "Replace parcel photo" : "Parcel photo (optional)"}</label>
      <input key={photo?.name || "empty"} id="photo" name="photo" className="auth-input" type="file" accept={photos.accept} disabled={busy}
        aria-describedby={errors.photo ? "photo-help photo-error" : "photo-help"}
        onChange={(event) => { if (event.target.files[0]) selectPhoto(event.target.files[0]); }} />
      <p id="photo-help" className="text-sm">{photos.description}</p>
      {errors.photo && <p id="photo-error" role="alert" className="text-sm text-rose-700">{String(errors.photo)}</p>}
      {!photo && draft.hadPhoto && <p role="status">Reselect your photo. Photos are kept only while this page is open.</p>}
      {!pending && (draft.hadPhoto || errors.photo) && <button type="button" className="plush-nav-link" onClick={() => selectPhoto(null)}>Remove photo</button>}
    </div>
  );

  return (
    <CustomerLayout>
          <h1 ref={title} tabIndex={-1} className="text-3xl font-bold">
            {pending ? "Booking awaiting confirmation" : reviewing ? "Review your booking" : "Book a delivery"}
          </h1>
          {saved && <p role="status" className="text-sm text-slate-600">
            {saved === "restored" ? "Draft restored from this browser." : saved === "unavailable"
              ? "This browser could not save the draft. Keep this page open until you have a receipt."
              : "Draft saved on this device."}
          </p>}
          {error && <p role="alert" className="text-rose-700">{error}</p>}
          {reviewing ? (
            <>
              {pending && <p>Check or retry this request before starting another booking. You can also <Link className="underline" to="/deliveries">look in My deliveries</Link> or <Link className="underline" to="/login?next=%2Fsubmit">sign in again</Link>.</p>}
              <dl className="grid gap-3 sm:grid-cols-2">
                {reviewFields(data).filter(([, value]) => value).map(([label, value]) => (
                  <div key={label} className="min-w-0 break-words"><dt className="plush-label">{label}</dt><dd>{value}</dd></div>
                ))}
              </dl>
              <p className="text-sm text-slate-600">Contents value is separate from the delivery charge.</p>
              {pending?.photo && !photo && photoInput}
              {photo && <p className="break-words text-sm">{photo.name}</p>}
              <div className="flex flex-wrap gap-3">
                {!pending && <button type="button" className="plush-nav-link" disabled={busy} onClick={() => { setReviewing(false); title.current?.focus(); }}>Edit details</button>}
                <button type="button" className="auth-button" disabled={busy} onClick={submit}>
                  {busy ? (photo ? "Processing photo and checking booking…" : "Checking booking…") : pending ? "Check or retry booking" : "Confirm and submit"}
                </button>
              </div>
            </>
          ) : (
            <form onSubmit={review} className="space-y-5">
              {field("service", "Delivery service", { required: true, choices: SERVICES })}
              {data.service && <>
                {field("booking_role", "Are you the sender, the recipient, or booking for someone else?", { required: true, choices: ROLES })}
                <p className="text-sm text-slate-600">Provide contacts you can reach in Ghana at both locations. Coverage depends on the pickup and delivery areas.</p>
                <ContactFields side="sender" campus={campus} field={field} savedAddress={<SavedAddressPicker side="pickup" pick={address => applyAddress("pickup", address)} />} />
                {campus && <fieldset className="plush-fieldset">
                  <legend className="plush-legend">Transport details (if known)</legend>
                  <div className="grid gap-4 sm:grid-cols-2">
                    {field("transport_operator", "Transport operator")}
                    {field("parcel_reference", "Parcel reference")}
                    {field("expected_arrival", "Expected arrival (date and time)")}
                  </div>
                </fieldset>}
                <ContactFields side="recipient" campus={campus} field={field} savedAddress={<SavedAddressPicker side="delivery" pick={address => applyAddress("delivery", address)} />} />
                <fieldset className="plush-fieldset">
                  <legend className="plush-legend">Parcel details</legend>
                  <div className="grid gap-4 sm:grid-cols-2">
                    {field("package_name", "Parcel name", { required: true })}
                    {field("package_type", "Contents", { required: true, choices: CONTENTS })}
                    {field("packed_size", "Approximate packed size", { required: true, choices: SIZES })}
                    {field("parcel_count", "Number of parcels", { required: true, type: "number", min: 1, step: 1, max: 2147483647 })}
                    {field("weight_known", "Do you know the total packed weight?", { required: true, choices: { true: "I know the weight", false: "I don’t know the weight" } })}
                    {data.weight_known === "true" && field("weight", "Total packed weight (kg)", { required: true, type: "number", min: "0.01", max: "99999999.99", step: "0.01" })}
                    {field("value", "Estimated total contents value (GHS)", { required: true, type: "number", min: 0, max: "9999999999.99", step: "0.01" })}
                    <p className="text-sm text-slate-600">This value is separate from the delivery charge. Enter 0 only if the contents have no estimated value.</p>
                    {field("description", data.package_type === "other" ? "Describe the contents" : "Mixed sizes or unusual items (optional)", { required: data.package_type === "other", maxLength: 2000 })}
                    {field("dimensions", "Approximate dimensions (optional)")}
                    {field("handling", "Handling or loading help (optional)", { maxLength: 500 })}
                  </div>
                </fieldset>
                {photoInput}
                {errors.detail && <p role="alert" className="text-rose-700">{String(errors.detail)}</p>}
                <button type="submit" className="auth-button">Review booking</button>
              </>}
            </form>
          )}
          {preview && !previewFailed && (
            <img src={preview} alt="Selected parcel photo preview" className="max-h-56 max-w-full rounded-lg object-contain" onError={() => setPreviewFailed(true)} />
          )}
          {previewFailed && <p role="status">Preview unavailable. Choose another image if needed.</p>}
    </CustomerLayout>
  );
}

export default function SubmitPage() {
  const { profile, userId, provider, token } = useAuth();
  const id = userId || profile?.username || profile?.email;
  if (!id || !token || !profile) return <p role="status">Opening your booking form…</p>;
  const account = `${provider || "legacy"}:${id}`;
  return <BookingForm key={account} account={account} token={token} profile={profile} expectedUserId={userId} />;
}
