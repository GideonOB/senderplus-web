import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useAuth } from "../authContext";
import { AUTH_PROVIDER } from "../auth/config";
import CustomerLayout, { Pages, RequestError } from "../components/CustomerLayout";
import { useDeliveryRequest } from "../hooks/useDeliveryRequest";
import { useCustomerMutation } from "../hooks/useCustomerMutation";

const CATEGORIES = {
  delivery: "Delivery question", address_change: "Address change request for review",
  cancellation: "Cancellation request for review", account: "Account help", other: "Other",
};

function FieldError({ fields, name }) {
  return fields[name] && <span role="alert" className="customer-error block">{String(fields[name])}</span>;
}

function OpenRequest() {
  const navigate = useNavigate();
  const [category, setCategory] = useState("delivery");
  const { send, busy, error, fields } = useCustomerMutation();
  const review = category === "address_change" || category === "cancellation";
  function submit(event) {
    event.preventDefault();
    send("/support-requests", {
      data: Object.fromEntries(new FormData(event.currentTarget)),
      done: ticket => navigate(`/support/${ticket.reference}`),
    });
  }
  return <form className="space-y-3" onSubmit={submit}>
    <h2 className="text-xl font-semibold">Open a support request</h2>
    {error && <RequestError>{error}</RequestError>}
    <fieldset className="grid gap-3 sm:grid-cols-2" disabled={busy}>
      <label>Category<select name="category" className="auth-input" value={category} onChange={event => setCategory(event.target.value)}>
        {Object.entries(CATEGORIES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
      </select></label>
      <label>Tracking code {review ? "(required)" : "(optional)"}
        <input name="tracking_id" className="auth-input" maxLength={32} required={review} />
        <FieldError fields={fields} name="tracking_id" />
      </label>
      <label className="sm:col-span-2">Subject<input name="subject" className="auth-input" required maxLength={160} />
        <FieldError fields={fields} name="subject" /></label>
      <label className="sm:col-span-2">Message<textarea name="message" className="auth-input" rows={4} required maxLength={4000} />
        <FieldError fields={fields} name="message" /></label>
    </fieldset>
    {review && <p>Staff will review this request and reply here. Submitting it leaves your booking in its current state.</p>}
    <button className="auth-button" disabled={busy}>{busy ? "Sending…" : "Submit request"}</button>
  </form>;
}

function SupportHistory({ page, go }) {
  const { result, retry } = useDeliveryRequest(`/support-requests?page=${page}`);
  const list = result?.data?.results;
  return <section className="space-y-3">
    <h2 className="text-xl font-semibold">My support requests</h2>
    {!result && <p role="status">Loading support requests…</p>}
    {result && !list && <RequestError retry={retry}>Could not load support requests.</RequestError>}
    {list?.length === 0 && <p>You haven’t opened any support requests.</p>}
    {list?.length > 0 && <ul className="divide-y">{list.map(ticket => <li key={ticket.reference} className="break-words py-3">
      <Link className="font-semibold underline" to={`/support/${ticket.reference}`}>{ticket.subject}</Link>
      <p>{ticket.status_display} · {new Date(ticket.updated_at).toLocaleString("en-GH")}</p>
    </li>)}</ul>}
    <Pages data={result?.data} page={page} change={go} />
  </section>;
}

export default function SupportPage() {
  const { isAuthenticated, userId, profile } = useAuth();
  const [params, setParams] = useSearchParams();
  const page = Math.max(1, Number(params.get("page")) || 1);
  const { result } = useDeliveryRequest("/help", { publicRequest: true });
  const channels = result?.data;
  return <CustomerLayout>
    <h1 className="text-3xl font-bold">Support</h1>
    <p>Use your tracking code to check a delivery. Sign in to open a private request about a booking or your account.</p>
    <div className="flex flex-wrap gap-2">
      <Link to="/track" className="plush-nav-link">Track a delivery</Link>
      {AUTH_PROVIDER === "supabase" && <Link to="/forgot-password" className="plush-nav-link">Reset your password</Link>}
      {!isAuthenticated && <Link to="/login?next=%2Fsupport" className="plush-nav-link">Sign in for private support</Link>}
    </div>
    <p>Open password recovery links in the browser where you requested them. Request a fresh link there if yours has expired.</p>
    {(channels?.phone || channels?.email || channels?.hours) && <dl className="break-words">
      {channels.phone && <div><dt>Phone</dt><dd><a className="underline" href={`tel:${channels.phone.replace(/[^+\d]/g, "")}`}>{channels.phone}</a></dd></div>}
      {channels.email && <div><dt>Email</dt><dd><a className="underline" href={`mailto:${encodeURIComponent(channels.email)}`}>{channels.email}</a></dd></div>}
      {channels.hours && <div><dt>Hours</dt><dd>{channels.hours}</dd></div>}
    </dl>}
    {isAuthenticated && <section key={userId || profile?.username || profile?.email} className="space-y-6">
      <OpenRequest />
      <SupportHistory page={page} go={next => setParams({ page: String(next) })} />
    </section>}
  </CustomerLayout>;
}

function Conversation({ reference }) {
  const [page, setPage] = useState(1);
  const [message, setMessage] = useState("");
  const path = `/support-requests/${reference}/messages`;
  const { result, retry } = useDeliveryRequest(`${path}?page=${page}`);
  const { send, busy, error, fields } = useCustomerMutation();
  return <section className="space-y-3">
    <h2 className="text-xl font-semibold">Replies and follow-ups</h2>
    {!result && <p role="status">Loading messages…</p>}
    {result && !result.data?.results && <RequestError retry={retry}>Could not load messages.</RequestError>}
    {result?.data?.results.length === 0 && <p>No replies or follow-ups yet.</p>}
    {result?.data?.results.length > 0 && <ul className="divide-y">
      {result.data.results.map(entry => <li key={entry.id} className="break-words py-3">
        <p className="font-semibold">{entry.from_staff ? "Sender+ Support" : "You"} · <time dateTime={entry.created_at}>{new Date(entry.created_at).toLocaleString("en-GH")}</time></p>
        <p className="whitespace-pre-wrap">{entry.message}</p>
      </li>)}
    </ul>}
    <Pages data={result?.data} page={page} change={setPage} />
    <form className="space-y-2" onSubmit={event => {
      event.preventDefault();
      send(path, { data: { message }, done: () => { setMessage(""); setPage(1); retry(); } });
    }}>
      {error && <RequestError>{error}</RequestError>}
      <label className="block">Add a follow-up
        <textarea className="auth-input" rows={4} required maxLength={4000} value={message} onChange={event => setMessage(event.target.value)} />
        <FieldError fields={fields} name="message" />
      </label>
      <button className="auth-button" disabled={busy}>{busy ? "Sending…" : "Send follow-up"}</button>
      <button type="button" className="plush-nav-link" onClick={retry}>Refresh replies</button>
    </form>
  </section>;
}

export function SupportDetailPage() {
  const { reference } = useParams();
  const { result, retry } = useDeliveryRequest(`/support-requests/${encodeURIComponent(reference)}`);
  const ticket = result?.data?.reference === reference ? result.data : null;
  return <CustomerLayout>
    <Link to="/support" className="plush-nav-link">Back to support</Link>
    <h1 className="break-words text-3xl font-bold">{ticket?.subject || "Support request"}</h1>
    {!result && <p role="status">Loading support request…</p>}
    {result && !ticket && <RequestError retry={retry}>{[403, 404].includes(result.status) ? "This request is unavailable to your account." : "Could not load the support request."}</RequestError>}
    {ticket && <>
      <p className="break-words">Reference <span className="font-mono">{ticket.reference}</span> · {ticket.status_display}</p>
      <p>{CATEGORIES[ticket.category]} · Opened {new Date(ticket.created_at).toLocaleString("en-GH")}</p>
      {ticket.tracking_id && <Link className="underline" to={`/deliveries/${encodeURIComponent(ticket.tracking_id)}`}>Related booking {ticket.tracking_id}</Link>}
      <p className="whitespace-pre-wrap break-words">{ticket.message}</p>
      <Conversation key={ticket.reference} reference={ticket.reference} />
    </>}
  </CustomerLayout>;
}
