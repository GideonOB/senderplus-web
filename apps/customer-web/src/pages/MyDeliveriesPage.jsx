import { Link, useLocation, useParams, useSearchParams } from "react-router-dom";

import { BUSINESS_PARTIES, CONTENTS, PURPOSES, ROLES, SERVICES, SIZES } from "../booking";
import PackagePhoto from "../components/PackagePhoto";
import CustomerLayout, { Pages, RequestError } from "../components/CustomerLayout";
import TrackingActions from "../components/TrackingActions";
import { BookingAddressSaves } from "./AddressesPage";
import { DELIVERY_STATUSES, GENERAL_STEPS, formatGhs, publicTrackingPath } from "../deliveryDisplay";
import { useDeliveryRequest } from "../hooks/useDeliveryRequest";

const EMAIL_STATUS = {
  queued: "Confirmation email queued.",
  sending: "Confirmation email is being processed.",
  accepted: "Confirmation email accepted by the mail provider.",
  failed: "Confirmation email could not be sent. Your booking is confirmed.",
  uncertain: "The mail provider outcome is unknown. Your booking is confirmed.",
};
const EARLIER_STEPS = Object.entries(DELIVERY_STATUSES).filter(([status]) => !GENERAL_STEPS.some(([current]) => current === status));

export function DeliverySummary({ delivery, search = "" }) {
  return <li className="py-3">
    <Link className="block break-words rounded-lg px-2 py-2 focus-visible:outline" to={{
      pathname: `/deliveries/${encodeURIComponent(delivery.tracking_id)}`, search,
    }}>
      <h3 className="font-semibold">{delivery.package_name}</h3>
      <p>{[PURPOSES[delivery.purpose] || SERVICES[delivery.service], delivery.status_display || DELIVERY_STATUSES[delivery.status]].filter(Boolean).join(" · ")}</p>
      <p className="text-sm"><span className="font-mono">{delivery.tracking_id}</span> · <DeliveryDate timestamp={delivery.created_at} /></p>
    </Link>
  </li>;
}

function DeliveryDate({ timestamp }) {
  return <time dateTime={timestamp}>{new Date(timestamp).toLocaleString("en-GH")}</time>;
}

export function MyDeliveriesPage() {
  const [params, setParams] = useSearchParams();
  const page = Math.max(1, Number(params.get("page")) || 1);
  const query = new URLSearchParams();
  for (const name of ["q", "purpose", "service", "status", "page"]) if (params.has(name)) query.set(name, params.get(name));
  const filters = ["q", "purpose", "service", "status"].some(name => query.has(name));
  const { result, retry } = useDeliveryRequest(`/deliveries?${query.size ? query : "page=1"}`);
  const list = Array.isArray(result?.data?.results) ? result.data : null;
  function filter(event) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    setParams([...values.entries()].filter(([, value]) => value.trim()).map(([name, value]) => [name, value.trim()]));
  }
  function go(page) {
    const next = new URLSearchParams(query);
    if (page > 1) next.set("page", String(page)); else next.delete("page");
    setParams(next);
  }
  return <CustomerLayout>
    <h1 className="text-3xl font-bold">My deliveries</h1>
    <p>Older or guest bookings may be missing. Use public tracking if you have a tracking code.</p>
    <form onSubmit={filter} key={query.toString()} className="grid gap-3 sm:grid-cols-3">
      <label>Search tracking code, parcel name or description<input name="q" maxLength={100} defaultValue={params.get("q") || ""} className="auth-input" /></label>
      {query.get("service") && <input type="hidden" name="service" value={query.get("service")} />}
      <div><label htmlFor="delivery-filter-purpose">Delivery purpose</label><select id="delivery-filter-purpose" name="purpose" defaultValue={params.get("purpose") || ""} className="auth-input">
        <option value="">All purposes</option>{Object.entries(PURPOSES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
      </select></div>
      <div><label htmlFor="delivery-filter-status">Status</label><select id="delivery-filter-status" name="status" defaultValue={params.get("status") || ""} className="auth-input">
        <option value="">All statuses</option>
        {[["General deliveries", GENERAL_STEPS], ["Earlier booking stages", EARLIER_STEPS]].map(([group, steps]) => <optgroup key={group} label={group}>
          {steps.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </optgroup>)}
      </select></div>
      <div className="flex gap-2 sm:col-span-3"><button className="auth-button">Search deliveries</button>
        {filters && <Link to="/deliveries" className="plush-nav-link">Clear filters</Link>}</div>
    </form>
    {!result && <p role="status">Loading deliveries…</p>}
    {result && !list && <><RequestError retry={retry}>Could not load your deliveries. Please try again.</RequestError>
      {page > 1 && <button className="plush-nav-link" onClick={() => go(1)}>Back to first page</button>}</>}
    {list?.results.length === 0 && <p>{filters ? "No deliveries match these filters." : "You don’t have any deliveries yet."}</p>}
    {list?.results.length > 0 && <ul className="divide-y">
      {list.results.map(delivery => <DeliverySummary key={delivery.tracking_id} delivery={delivery} search={query.size ? `?${query}` : ""} />)}
    </ul>}
    <Pages data={list} page={page} change={go} />
  </CustomerLayout>;
}

function DeliveryFields({ title, fields }) {
  return (
    <section className="workspace-panel booking-section">
      <h2>{title}</h2>
      <dl className="review-fields">
        {fields.filter(([, value]) => value != null && value !== "").map(([label, value]) => (
          <div key={label}>
            <dt className="plush-label">{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function DeliveryDetailPage() {
  const { trackingId } = useParams();
  const { search } = useLocation();
  const { result, retry } = useDeliveryRequest(`/deliveries/${encodeURIComponent(trackingId)}`, { poll: true });
  const delivery = result?.data?.tracking_id === trackingId ? result.data : null;
  const photoUrl = delivery?.photo_url;

  return (
    <CustomerLayout workspace>
      <div className="receipt-layout"><header className="booking-heading">
        <Link to={`/deliveries${search}`} className="back-link print:hidden">Back to My deliveries</Link>
        {delivery && <p className="section-label">Booking confirmation</p>}
        <h1>{delivery?.package_name || "Delivery details"}</h1>
      </header>

      {!result && <p role="status" className="text-sm text-slate-600">Loading delivery details…</p>}
      {result?.status === 404 && <RequestError>Delivery not found or unavailable to this account.</RequestError>}
      {result && result.status !== 404 && !delivery && (
        <RequestError retry={retry}>{[401, 403].includes(result.status) ? "Sign in with the booking account to view this delivery." : "Could not load the delivery details. Please try again."}</RequestError>
      )}
      {delivery && (
        <>
          <p className="hidden print:block">Sender+ booking confirmation</p>
          {result.stale && <RequestError retry={retry}>Showing the last available booking details. Automatic refresh is temporarily unavailable.</RequestError>}
          <div className="workspace-panel receipt-summary">
            <p className="booking-status">{delivery.status_display || delivery.status}</p>
            <p>Tracking ID <span className="break-all font-mono font-semibold">{delivery.tracking_id}</span></p>
            <p>Booked <DeliveryDate timestamp={delivery.created_at} /></p>
            <p>Last updated <DeliveryDate timestamp={delivery.updated_at} /></p>
            {EMAIL_STATUS[delivery.booking_email_state] && <p className="print:hidden">{EMAIL_STATUS[delivery.booking_email_state]}</p>}
            <div className="card-links print:hidden"><Link to={publicTrackingPath(delivery.tracking_id)} className="primary-action">Track this delivery</Link>
              <button type="button" onClick={retry} className="text-link">Refresh delivery</button></div>
            <TrackingActions key={`share-${delivery.tracking_id}`} code={delivery.tracking_id} print />
          </div>
          {delivery.booking_role && <DeliveryFields title="Booking" fields={[
            ["Original service", delivery.service !== "general" ? SERVICES[delivery.service] : null], ["Your role", ROLES[delivery.booking_role]],
            ["Delivery purpose", PURPOSES[delivery.purpose]], ["Business party", BUSINESS_PARTIES[delivery.business_party]],
            ["Transport operator", delivery.transport_operator], ["Parcel reference", delivery.parcel_reference],
            ["Expected arrival", delivery.expected_arrival],
          ]} />}
          <div className="grid gap-4 md:grid-cols-2">
            <DeliveryFields title={delivery.booking_role ? "Pickup and collection contact" : "Sender"} fields={[
              ["Name", delivery.sender_name],
              ["Business or trading name", delivery.sender_business_name],
              ["Phone", delivery.sender_phone],
              ["Email", delivery.sender_email],
              ["Address", delivery.sender_address], ["Area", delivery.pickup_area], ["Region", delivery.pickup_region],
              ["GhanaPostGPS", delivery.pickup_gps], ["Landmark or instructions", delivery.pickup_instructions],
            ]} />
            <DeliveryFields title={delivery.booking_role ? "Delivery and recipient contact" : "Recipient"} fields={[
              ["Name", delivery.recipient_name],
              ["Business or trading name", delivery.recipient_business_name],
              ["Phone", delivery.recipient_phone],
              ["Email", delivery.recipient_email],
              ["Address", delivery.recipient_address], ["Area", delivery.delivery_area], ["Region", delivery.delivery_region],
              ["GhanaPostGPS", delivery.delivery_gps], ["Landmark or instructions", delivery.delivery_instructions],
              ["Campus", delivery.campus], ["Hall", delivery.hall],
            ]} />
          </div>
          <DeliveryFields title="Package details" fields={[
            ["Contents", delivery.service === "general" ? delivery.package_name : CONTENTS[delivery.package_type] || delivery.package_type],
            ["Number of parcels", delivery.parcel_count],
            ["Approximate packed size", SIZES[delivery.packed_size]],
            ["Total packed weight", delivery.weight_known === false ? "Unknown" : Number(delivery.weight) > 0 ? `${delivery.weight} kg` : "Not recorded"],
            ["Estimated total contents value", delivery.value == null ? "Not recorded" : formatGhs(delivery.value)],
            ["Description", delivery.description],
            ["Dimensions", delivery.dimensions], ["Handling or loading", delivery.handling],
          ]} />
          {delivery.milestones?.length > 0 && (
            <section className="workspace-panel booking-section">
              <h2>Confirmed milestones</h2>
              <ol>{delivery.milestones.map(({ action, recorded_at }, index) => (
                <li key={index}>
                  {{ arrive: "Driver arrived at pickup", collect: "Parcel collected", deliver: "Delivered" }[action]}
                  {" · "}<DeliveryDate timestamp={recorded_at} />
                </li>
              ))}</ol>
              {delivery.milestones.some(item => item.action === "deliver") && (
                <details className="print:hidden">
                  <summary className="text-link cursor-pointer">Delivery proof</summary>
                  <PackagePhoto state="available" alt="Delivery proof" accessPath={`/deliveries/${encodeURIComponent(trackingId)}/proof`} />
                </details>
              )}
            </section>
          )}
          <section aria-label="Package photo" className="workspace-panel booking-section print:hidden">
            <h2 className="font-semibold text-slate-900">Package photo</h2>
            <PackagePhoto photoUrl={photoUrl} state={delivery.photo_state} accessPath={`/deliveries/${encodeURIComponent(trackingId)}/photo`} />
          </section>
          <BookingAddressSaves key={`addresses-${delivery.tracking_id}`} delivery={delivery} />
        </>
      )}
      </div>
    </CustomerLayout>
  );
}
