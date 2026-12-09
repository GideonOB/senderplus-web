import { Link } from "react-router-dom";
import { useAuth } from "../authContext";
import CustomerLayout, { RequestError } from "../components/CustomerLayout";
import { DELIVERY_STATUSES, publicTrackingPath } from "../deliveryDisplay";
import { useDeliveryRequest } from "../hooks/useDeliveryRequest";

function Status({ row }) {
  return <span className="booking-status">{row.status_display || DELIVERY_STATUSES[row.status]}</span>;
}

function DeliveryActivity({ dashboard }) {
  if (!dashboard.counts.total) return <section className="workspace-panel first-booking">
    <span className="parcel-mark" aria-hidden="true"><i /></span>
    <h2>Your first delivery starts here.</h2>
    <p>Have the pickup and delivery contacts ready, along with a short description of your package. You can return here to follow your booking.</p>
  </section>;

  return <>
    <section className="workspace-panel" aria-labelledby="active-title">
      <div className="section-top"><h2 id="active-title">Active deliveries</h2><span className="section-count">{dashboard.counts.active}</span></div>
      {dashboard.active.length ? <ul className="active-list">{dashboard.active.map(row => <li key={row.tracking_id}>
        <Status row={row} />
        <h3><Link to={`/deliveries/${row.tracking_id}`}>{row.package_name}</Link></h3>
        {(row.pickup_area || row.delivery_area) && <p className="route-line">{[row.pickup_area, row.delivery_area].filter(Boolean).join(" → ")}</p>}
        <div className="card-links"><Link to={`/deliveries/${row.tracking_id}`}>View details</Link>
          <Link to={publicTrackingPath(row.tracking_id)}>Track package <i className="link-chevron" aria-hidden="true" /></Link></div>
      </li>)}</ul> : <p>Your completed bookings are in your delivery history.</p>}
    </section>
    <section className="workspace-panel" aria-labelledby="recent-title">
      <div className="section-top"><h2 id="recent-title">Recent bookings</h2><Link className="text-link" to="/deliveries">View history</Link></div>
      <ul className="recent-list">{dashboard.recent.map(row => <li key={row.tracking_id}>
        <Link to={`/deliveries/${row.tracking_id}`}>
          <div><strong>{row.package_name}</strong><time dateTime={row.created_at}>{new Date(row.created_at).toLocaleDateString("en-GH", { day: "numeric", month: "short", year: "numeric" })}</time></div>
          <Status row={row} /><span aria-hidden="true">›</span>
        </Link>
      </li>)}</ul>
    </section>
  </>;
}

export default function HomePage() {
  const { profile } = useAuth();
  const { result, retry } = useDeliveryRequest("/dashboard");
  const dashboard = result?.data?.counts ? result.data : null;
  const firstName = profile?.first_name?.trim();
  return <CustomerLayout workspace>
    <section className="dashboard-hero">
      <div className="hero-copy">
        <p className="greeting"><span>{firstName ? `Hello, ${firstName}` : "Welcome to Sender+"}</span></p>
        <h1>Deliveries for campus, business and everyday life.</h1>
        <p className="hero-tagline">Let’s bridge Ghana one package at a time.</p>
        <div className="hero-actions"><Link className="primary-action" to="/submit">Arrange a delivery <span aria-hidden="true">→</span></Link>
          <Link className="secondary-action" to="/track">Track a package</Link></div>
      </div>
      <picture className="hero-photo">
        <source type="image/webp" srcSet="/hero-package-480.webp 480w, /hero-package-800.webp 800w, /hero-package-1200.webp 1200w"
          sizes="(max-width: 680px) 96vw, (max-width: 1230px) 46vw, 555px" />
        <img src="/hero-package.jpg" width="1536" height="1024" alt="A Sender+ team member holding a parcel beside a delivery van" fetchPriority="high" />
      </picture>
    </section>
    <div className="dashboard-body">
      <div className="activity-column">
        {!result && <div className="workspace-panel" role="status">Loading dashboard…</div>}
        {result && !dashboard && <div className="workspace-panel"><RequestError retry={retry}>Could not load your dashboard. You can still arrange or track a delivery.</RequestError></div>}
        {dashboard && <DeliveryActivity dashboard={dashboard} />}
      </div>
      <aside className="workspace-panel dashboard-shortcuts"><h2>Quick links</h2>
        {[["/addresses", "Saved addresses", "Manage pickup and delivery contacts"], ["/deliveries", "Delivery history", "Find a previous booking"], ["/support", "Help and support", "Get help with a delivery"]].map(([path, title, hint]) =>
          <Link key={path} to={path}><span><strong>{title}</strong><small>{hint}</small></span><i className="link-chevron" aria-hidden="true" /></Link>)}
      </aside>
    </div>
  </CustomerLayout>;
}
