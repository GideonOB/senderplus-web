import { Link, useNavigate } from "react-router-dom";
import CustomerLayout, { RequestError } from "../components/CustomerLayout";
import { useDeliveryRequest } from "../hooks/useDeliveryRequest";
import { DeliverySummary } from "./MyDeliveriesPage";

export default function HomePage() {
  const { result, retry } = useDeliveryRequest("/dashboard");
  const navigate = useNavigate();
  const dashboard = result?.data?.counts ? result.data : null;
  return (
    <CustomerLayout>
      <h1 className="text-3xl font-bold">Your deliveries</h1>
      <button type="button" className="auth-button" onClick={() => navigate("/submit")}>Book a delivery</button>
      {!result && <p role="status">Loading dashboard…</p>}
      {result && !dashboard && <RequestError retry={retry}>Could not load your dashboard.</RequestError>}
      {dashboard && <>
        <dl className="grid grid-cols-3 gap-2">
          {["active", "completed", "total"].map(key => <div className="rounded-lg border p-2 sm:p-4" key={key}>
            <dt className="capitalize">{key}</dt><dd className="text-2xl font-semibold">{dashboard.counts[key]}</dd>
          </div>)}
        </dl>
        {[["Active deliveries", dashboard.active], ["Recent bookings", dashboard.recent]].map(([title, rows]) =>
          <section key={title} className="space-y-2">
            <h2 className="text-xl font-semibold">{title}</h2>
            {rows.length ? <ul className="divide-y">{rows.map(row => <DeliverySummary key={row.tracking_id} delivery={row} />)}</ul>
              : <p>{title === "Recent bookings" ? "You don’t have any bookings yet." : "You don’t have any active deliveries."}</p>}
          </section>
        )}
        <Link className="plush-nav-link inline-block" to="/deliveries">See all deliveries</Link>
      </>}
    </CustomerLayout>
  );
}
