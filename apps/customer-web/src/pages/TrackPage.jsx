import { useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";

import CustomerLayout, { RequestError } from "../components/CustomerLayout";
import TrackingActions from "../components/TrackingActions";
import { useAuth } from "../authContext";
import PackagePhoto from "../components/PackagePhoto";
import { useDeliveryRequest } from "../hooks/useDeliveryRequest";
import { GENERAL_STEPS } from "../deliveryDisplay";

const STATUS_STEPS = [
  ["waiting_bus", "Waiting for package to reach bus station"],
  ["en_route_campus", "Package in our van en route to campus"],
  ["at_campus_hub", "Package at our campus hub"],
  ["delivered", "Package delivered to recipient"],
];

const DOORSTEP_STEPS = [
  ["awaiting_pickup", "Awaiting pickup"],
  ["out_for_delivery", "Out for doorstep delivery"],
  ["doorstep_delivered", "Delivered to recipient"],
];

function BookingPhoto({ trackingId }) {
  const { isAuthenticated } = useAuth();
  const path = isAuthenticated ? `/deliveries/${encodeURIComponent(trackingId)}` : null;
  const { result, retry } = useDeliveryRequest(path, { poll: true });

  if (!isAuthenticated || [401, 403, 404].includes(result?.status)) return null;
  if (!result) return <p role="status" className="mt-5 text-sm text-slate-600">Checking for your package photo…</p>;

  const delivery = result.data?.tracking_id === trackingId ? result.data : null;
  if (!delivery) {
    return (
      <div className="mt-5 space-y-2 text-sm">
        <p role="alert" className="text-slate-600">Could not load your package photo. Tracking is still available.</p>
        <button type="button" onClick={retry} className="plush-nav-link">Retry photo</button>
      </div>
    );
  }

  return (
    <section aria-label="Your package photo" className="mt-6 space-y-3 border-t border-slate-200/80 pt-5">
      <h2 className="font-semibold text-slate-900">Package photo</h2>
      {result.stale && <RequestError retry={retry}>The last available photo is shown. Automatic refresh is temporarily unavailable.</RequestError>}
      <PackagePhoto photoUrl={delivery.photo_url} state={delivery.photo_state} accessPath={`${path}/photo`} />
      <p className="text-xs text-slate-600">Only visible here to the account that booked this delivery.</p>
      <Link to={path} className="plush-nav-link inline-block text-sm">View delivery details</Link>
    </section>
  );
}

export default function TrackPage() {
  const [params, setParams] = useSearchParams();
  const [photoRefresh, setPhotoRefresh] = useState(0);
  const location = useLocation();
  const raw = params.get("code");
  const code = /^[a-z0-9_-]{1,32}$/i.test(raw || "") ? raw : "";
  const { result, retry } = useDeliveryRequest(code ? `/track/${encodeURIComponent(code)}` : null, {
    poll: true, publicRequest: true,
  });
  const pkg = result?.data?.tracking_id === code ? result.data : null;
  const steps = [GENERAL_STEPS, DOORSTEP_STEPS, STATUS_STEPS].find(sequence => sequence.some(([status]) => status === pkg?.status));

  function submit(event) {
    event.preventDefault();
    const next = new FormData(event.currentTarget).get("code").trim();
    if (next === code) refresh();
    else setParams({ code: next });
  }

  function refresh() {
    retry();
    setPhotoRefresh(value => value + 1);
  }

  return <CustomerLayout>
    <h1 className="text-3xl font-bold">Track a package</h1>
    <form key={raw ?? "manual"} onSubmit={submit} className="flex flex-col gap-2 sm:flex-row sm:items-end">
      <label className="min-w-0 flex-1">Tracking ID
        <input name="code" className="auth-input" defaultValue={raw ?? location.state?.trackingId ?? ""} required maxLength={32} />
      </label>
      <button type="submit" className="auth-button">Track Package</button>
    </form>
    {raw !== null && !code && <RequestError>Enter a valid tracking code.</RequestError>}
    {code && !result && <p role="status">Checking delivery status…</p>}
    {result && !pkg && <RequestError retry={retry}>{result.status === 404
      ? "We couldn’t find a package with that ID. Check the tracking code."
      : "Could not check tracking. Please try again."}</RequestError>}
    {pkg && <section className="space-y-4" aria-label="Tracking result" aria-live="polite">
      <p className="font-mono font-semibold">{pkg.tracking_id}</p>
      <p className="customer-status w-fit rounded-lg px-3 py-1 font-semibold">{pkg.status_display || pkg.status}</p>
      <p>Last updated <time dateTime={pkg.updated_at}>{new Date(pkg.updated_at).toLocaleString("en-GH")}</time></p>
      {result.stale && <RequestError>Showing the last available status. Automatic refresh is temporarily unavailable.</RequestError>}
      <button type="button" onClick={refresh} className="plush-nav-link">Refresh status</button>
      {steps && <><h2 className="font-semibold">Possible delivery stages</h2>
      <ol className="list-decimal space-y-1 pl-6">
        {steps.map(([status, label]) => <li key={status} aria-current={status === pkg.status ? "step" : undefined}>
          {status === pkg.status ? <strong>{label} (current)</strong> : label}
        </li>)}
      </ol></>}
      <TrackingActions key={`share-${pkg.tracking_id}`} code={pkg.tracking_id} />
      <BookingPhoto key={`photo-${pkg.tracking_id}-${photoRefresh}`} trackingId={pkg.tracking_id} />
    </section>}
  </CustomerLayout>;
}
