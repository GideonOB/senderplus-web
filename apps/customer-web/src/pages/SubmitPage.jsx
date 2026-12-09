import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { apiFetch } from "../api";
import { useAuth } from "../authContext";
import {
  BUSINESS_PARTIES, CONTENTS, PURPOSES, ROLES, SERVICES, SIZES, bookingPhotoIdentity, changeBookingField,
  convertLegacyDraft, generalPayload, readBookingDraft, removeBookingDraft, storeBookingDraft,
} from "../booking";
import CustomerLayout from "../components/CustomerLayout";
import { BookingReview, Choices, ContactFields } from "../components/BookingSections";
import { useDeliveryRequest } from "../hooks/useDeliveryRequest";
import { ghanaPhone } from "../phones";
import { photoPolicy } from "../photoPolicy";

const SECTIONS = [["about", "About this delivery"], ["pickup", "Pickup"], ["delivery", "Delivery"], ["package", "Package"]];

function focusField(form, name) {
  const element = form?.elements.namedItem(name);
  const control = element?.focus ? element : element?.[0];
  if (!control) return false;
  const details = control.closest("details");
  if (details) details.open = true;
  control.focus();
  return true;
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
  const [draft, setDraft] = useState(() => loaded.draft || { version: 2, data: { parcel_count: "1" }, pending: null });
  const [saved, setSaved] = useState(loaded.draft ? "restored" : loaded.storageFailed ? "unavailable" : "");
  const [photo, setPhoto] = useState(null);
  const [preview, setPreview] = useState("");
  const [previewFailed, setPreviewFailed] = useState(false);
  const [reviewing, setReviewing] = useState(Boolean(draft.pending));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [errors, setErrors] = useState({});
  const locked = useRef(false);
  const active = useRef(false);
  const title = useRef(null);
  const form = useRef(null);
  const focusAfterChange = useRef(null);
  const { data, pending } = draft;
  const legacy = draft.version !== 2;
  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);
  useEffect(() => {
    if (!focusAfterChange.current) return;
    if (!focusField(form.current, focusAfterChange.current)) title.current?.focus();
    focusAfterChange.current = null;
  }, [reviewing, pending, errors, legacy]);
  useEffect(() => () => {
    if (preview) URL.revokeObjectURL(preview);
  }, [preview]);

  function save(next, convertedFrom) {
    next = { ...next, key: next.key || crypto.randomUUID() };
    setDraft(next);
    try {
      storeBookingDraft(localStorage, account, next);
      if (convertedFrom) removeBookingDraft(localStorage, account, convertedFrom);
      setSaved("saved");
    } catch {
      setSaved("unavailable");
    }
  }

  function update(name, value) {
    save(changeBookingField(draft, name, value, profile));
    setErrors(previous => {
      if (["purpose", "business_party", "weight_known"].includes(name)) return {};
      const next = { ...previous, [name]: null };
      if (name.endsWith("_business_name")) delete next[name.replace(/_name$/, "_profile")];
      return next;
    });
    setError("");
  }

  function applyAddress(side, address) {
    const place = side === "sender" ? "pickup" : "delivery";
    const next = {
      ...data, [side + "_name"]: address.contact_name, [side + "_phone"]: address.phone,
      [side + "_address"]: address.address, [side + "_email"]: "",
      [place + "_area"]: address.town, [place + "_region"]: address.region, [place + "_gps"]: address.ghana_post_gps,
      [place + "_instructions"]: [address.instructions, address.campus, address.hall].filter(Boolean).join(" · "),
    };
    const contactSources = { ...draft.contactSources };
    for (const key of ["name", "phone", "email"]) contactSources[`${side}_${key}`] = "entered";
    save({ ...draft, data: next, contactSources });
    setErrors({});
  }

  function applyBusiness(side, business) {
    const area = side === "sender" ? "pickup_area" : "delivery_area";
    const next = { ...data, [`${side}_business_name`]: business.name, [`${side}_business_profile`]: business.id };
    next[`${side}_address`] ||= business.address;
    next[area] ||= business.town;
    delete next[`save_${side}_business`];
    save({ ...draft, data: next });
    setErrors({});
  }

  function selectPhoto(file) {
    const failure = photos.error(file);
    setErrors(previous => ({ ...previous, photo: failure || null }));
    setPhoto(failure ? null : file);
    setPreview(file && !failure ? URL.createObjectURL(file) : "");
    setPreviewFailed(false);
    if (!pending) save({ ...draft, hadPhoto: Boolean(file) });
  }

  function review(event) {
    event.preventDefault();
    const issues = {};
    for (const control of event.currentTarget.elements) {
      if (!control.name || !control.willValidate || issues[control.name]) continue;
      if (control.validity.valueMissing || (control.required && !control.value.trim())) {
        if (control.name.endsWith("_business_name")) issues[control.name] = "Enter the business or trading name.";
        else if (control.name.endsWith("_address")) issues[control.name] = "Enter an address or location name.";
        else issues[control.name] = control.type === "radio" || control.tagName === "SELECT" ? "Choose an option." : "This field is required.";
      } else if (!control.validity.valid) {
        issues[control.name] = control.validationMessage;
      } else if (control.maxLength > 0 && control.value.length > control.maxLength) {
        issues[control.name] = `Use ${control.maxLength} characters or fewer.`;
      }
    }
    const normalized = { ...data };
    for (const name of ["sender_phone", "recipient_phone"]) {
      normalized[name] = ghanaPhone(data[name] || "");
      if (!normalized[name]) issues[name] = "Enter a Ghana contact number using 0 or +233.";
    }
    if (errors.photo) issues.photo = errors.photo;
    else if (draft.hadPhoto && !photo) issues.photo = "Reselect the photo or remove it before reviewing.";
    if (Object.keys(issues).length) {
      setErrors(issues);
      setError("Check the highlighted details before reviewing your booking.");
      focusField(event.currentTarget, Object.keys(issues)[0]);
      return;
    }
    save({ ...draft, data: normalized });
    setErrors({});
    setError("");
    focusAfterChange.current = "title";
    setReviewing(true);
  }

  function openReceipt(trackingId) {
    if (!/^[a-z0-9_-]{1,32}$/i.test(trackingId || "")) {
      throw new Error("We couldn’t open the receipt. Check this booking again.");
    }
    try {
      removeBookingDraft(localStorage, account, draft);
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
          throw new Error("Could not check the booking yet. Try again.");
        }
      }

      const identity = await bookingPhotoIdentity(photo);
      if (attempt && (attempt.photo?.name !== identity?.name || attempt.photo?.hash !== identity?.hash)) {
        throw new Error("Reselect the original photo to retry this request. You can also check My deliveries.");
      }
      if (!attempt) {
        attempt = { key: draft.key || crypto.randomUUID(), photo: identity, payload: generalPayload(data) };
        save({ ...draft, pending: attempt });
      }
      const body = new FormData();
      for (const [name, value] of Object.entries(attempt.payload || data)) {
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
        const issues = response.status === 413 ? { photo: result.detail || "Choose a smaller photo." } : result;
        setErrors(response.status === 503 ? {} : issues);
        setReviewing(false);
        setError(response.status === 503
          ? "The photo could not be stored and the booking was not submitted. Retry with your current photo, replace it, or remove it."
          : "Check the highlighted booking details and review again.");
        const field = Object.keys(issues).find(key => !["detail", "code"].includes(key));
        focusAfterChange.current = field?.replace(/_business_profile$/, "_business_name") || "title";
      } else if ([401, 403].includes(response.status)) {
        throw new Error("Sign in again to retry. Your draft is kept.");
      } else if (response.status === 409) {
        throw new Error("These details differ from the original submission. Look in My deliveries for the receipt.");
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
    const { choices, multiline, ...props } = options;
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
        ) : multiline ? <textarea rows={2} {...attributes} /> : <input maxLength={255} {...attributes} />}
        {errors[name] && <p id={`${name}-error`} className="field-error">{String(errors[name])}</p>}
      </div>
    );
  }

  const photoInput = (
    <div className="space-y-2">
      <label htmlFor="photo" className="plush-label">{photo ? "Replace parcel photo" : "Parcel photo (optional)"}</label>
      <input key={photo?.name || "empty"} id="photo" name="photo" className="auth-input" type="file" accept={photos.accept} disabled={busy} aria-invalid={Boolean(errors.photo)}
        aria-describedby={errors.photo ? "photo-help photo-error" : "photo-help"}
        onChange={(event) => { if (event.target.files[0]) selectPhoto(event.target.files[0]); }} />
      <p id="photo-help" className="text-sm">{photos.description}</p>
      {errors.photo && <p id="photo-error" role="alert" className="field-error">{String(errors.photo)}</p>}
      {!photo && draft.hadPhoto && <p role="status">Reselect your photo. Photos are kept only while this page is open.</p>}
      {!pending && (draft.hadPhoto || errors.photo) && <button type="button" className="plush-nav-link" onClick={() => selectPhoto(null)}>Remove photo</button>}
    </div>
  );

  const imagePreview = <>
    {preview && !previewFailed && <figure className="photo-preview">
      <img src={preview} alt="Selected parcel photo preview" onError={() => setPreviewFailed(true)} />
      <figcaption>{photo?.name}</figcaption>
    </figure>}
    {previewFailed && <p role="status">Preview unavailable. You can choose another image.</p>}
  </>;
  const roleHint = data.booking_role === "third_party"
    ? "Enter the contacts at pickup and delivery. You’ll manage this booking from your account."
    : data.booking_role && "We’ve suggested your available contact details. You can change who hands over or receives the package.";
  const visibleData = pending?.payload || (legacy ? data : generalPayload(data));
  const heading = pending ? "Booking awaiting confirmation" : reviewing ? "Review your booking" : "Arrange a delivery";

  return <CustomerLayout workspace>
    <div className="booking-heading">
      <Link className="back-link" to="/home">← Dashboard</Link>
      <h1 ref={title} tabIndex={-1}>{heading}</h1>
      {!reviewing && !legacy && <p>Coverage depends on the pickup and delivery areas. Fields are required unless marked optional.</p>}
      {reviewing && !pending && <p>Check the details below before you confirm.</p>}
      {saved && <p role="status" className="draft-note">{saved === "restored" ? "Draft restored from this browser."
        : saved === "unavailable" ? "This browser couldn’t save your draft. Keep this page open until you have a receipt." : "Draft saved on this device."}</p>}
    </div>
    {error && <p role="alert" className="form-alert">{error}</p>}
    {legacy && !pending ? <section className="workspace-panel booking-section">
      <h2>Your earlier booking draft</h2>
      <p>This draft used {SERVICES[data.service] || "the previous booking form"}. You can bring its contacts, locations and package details into the new form, then choose a delivery purpose and review them.</p>
      <button type="button" className="primary-action" onClick={() => {
        focusAfterChange.current = "title"; setError(""); setErrors({}); setReviewing(false); save(convertLegacyDraft(draft), draft);
      }}>Use these details in the new form</button>
    </section> : reviewing ? <>
      {pending && <div className="workspace-panel recovery-note">
        {legacy && <p>This booking used the earlier form. We’ll check the original submission with its original details.</p>}
        <p>Check this booking before starting another. You can also <Link className="text-link" to="/deliveries">look in My deliveries</Link> or <Link className="text-link" to="/login?next=%2Fsubmit">sign in again</Link>.</p>
      </div>}
      <BookingReview data={visibleData}>{imagePreview}{pending?.photo && photoInput}</BookingReview>
      <div className="booking-actions">
        {!pending && <button type="button" className="secondary-action" disabled={busy} onClick={() => {
          focusAfterChange.current = "title"; setReviewing(false);
        }}>Edit details</button>}
        <button type="button" className="primary-action" disabled={busy} onClick={submit}>
          {busy ? "Checking booking…" : pending ? "Check or retry booking" : "Confirm and submit"}
        </button>
      </div>
    </> : <div className="booking-columns">
      <nav className="booking-index" aria-label="Booking sections">
        {SECTIONS.map(([key, label]) => <a href={`#${key}`} key={key}>{label}</a>)}
      </nav>
      <form ref={form} noValidate onSubmit={review} className="booking-form">
        <section className="workspace-panel booking-section" id="about" aria-labelledby="about-title">
          <h2 id="about-title">About this delivery</h2>
          <Choices name="booking_role" question="What is your role in this delivery?" choices={ROLES} value={data.booking_role}
            update={update} error={errors.booking_role} hint={roleHint} />
          <Choices name="purpose" question="Is this a personal or business delivery?" choices={PURPOSES} value={data.purpose}
            update={update} error={errors.purpose} hint={<><strong>Business delivery</strong><span> · For orders, stock, supplies or other business purposes.</span></>} />
          {data.purpose === "business" && <Choices name="business_party" question="Which party is the business?" choices={BUSINESS_PARTIES}
            value={data.business_party} update={update} error={errors.business_party} />}
        </section>
        {["sender", "recipient"].map(side => <ContactFields key={side} side={side} data={data} field={field} errors={errors}
          change={update} applyAddress={applyAddress} applyBusiness={applyBusiness} />)}
        <section className="workspace-panel booking-section" id="package" aria-labelledby="package-title">
          <h2 id="package-title">Package</h2>
          {field("package_name", "What’s in the package?", { required: true, placeholder: "e.g. Three textbooks and a notebook" })}
          <div className="field-grid">
            {field("parcel_count", "Number of parcels", { type: "number", required: true, min: 1, max: 2147483647, step: 1 })}
            {field("packed_size", "Approximate packed size", { choices: SIZES, required: true })}
            {field("weight_known", "Do you know the total packed weight?", { choices: { true: "I know the weight", false: "I don’t know the weight" }, required: true })}
            {data.weight_known === "true" && field("weight", "Total packed weight (kg)", { required: true, type: "number", min: "0.01", max: "99999999.99", step: "0.01" })}
          </div>
          {data.weight_known === "false" && <p className="field-note">A shoebox is small, a backpack is medium and a suitcase is large. We may contact you to clarify the size or weight.</p>}
          {field("value", "Estimated total contents value (GHS)", { type: "number", min: 0, max: "9999999999.99", step: "0.01", required: true, "aria-description": "This is separate from the delivery charge." })}
          <p className="field-note">This is separate from the delivery charge. Enter 0 only if the contents have no estimated value.</p>
          <details className="optional-details" open={Boolean(draft.hadPhoto || data.dimensions || data.handling || data.description)}>
            <summary>Photo, dimensions and handling <small>Optional</small></summary>
            <div className="field-grid">
              {field("dimensions", "Approximate dimensions", { placeholder: "Length × width × height, in cm" })}
              {field("handling", "Handling or loading instructions", { maxLength: 500, multiline: true })}
              {data.package_type != null && field("package_type", "Contents category", { choices: CONTENTS })}
              {data.description != null && field("description", "Parcel notes", { maxLength: 2000, multiline: true })}
            </div>
            {photoInput}{imagePreview}
          </details>
        </section>
        {errors.detail && <p role="alert" className="form-alert">{String(errors.detail)}</p>}
        <div className="booking-actions"><button className="primary-action" type="submit">Review booking <span aria-hidden="true">→</span></button></div>
      </form>
    </div>}
  </CustomerLayout>;
}

export default function SubmitPage() {
  const { profile, userId, provider, token } = useAuth();
  const id = userId || profile?.username || profile?.email;
  if (!id || !token || !profile) return <p role="status">Opening your booking form…</p>;
  const account = `${provider || "legacy"}:${id}`;
  return <BookingForm key={account} account={account} token={token} profile={profile} expectedUserId={userId} />;
}
