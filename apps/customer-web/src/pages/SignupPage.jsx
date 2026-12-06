import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../authContext";
import { getSafeNextPath } from "../authRedirect";
import { accountPhone } from "../phones";

export default function SignupPage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = getSafeNextPath(params.get("next"));
  const { signup, provider } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [fields, setFields] = useState({});

  async function submit(event) {
    event.preventDefault();
    const form = Object.fromEntries(new FormData(event.currentTarget));
    const phone = accountPhone(form.phone_number);
    setError("");
    setFields({});
    if (!phone) {
      setFields({ phone_number: "Include a country code, or use a Ghana number beginning with 0." });
      event.currentTarget.elements.phone_number.focus();
      return;
    }
    const [first, ...last] = form.name.trim().split(/\s+/);
    if (!first) {
      setFields({ name: "Enter your name." });
      return;
    }
    setBusy(true);
    try {
      const result = await signup({
        email: form.email, password: form.password, gender: form.gender,
        phone_number: phone, first_name: first, last_name: last.join(" "),
      }, next);
      if (provider === "supabase" && !result.requires_confirmation) {
        navigate(next, { replace: true });
      } else {
        navigate("/confirm", { state: { email: form.email, purpose: "signup", next } });
      }
    } catch (failure) {
      setError(failure.message);
      setFields(failure.fieldErrors || {});
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-card w-full max-w-md p-7 md:p-9">
        <h1 className="text-3xl font-bold text-slate-900">Create your Sender+ account</h1>
        {error && <p role="alert" className="mt-4 text-rose-700">{error}</p>}
        <form onSubmit={submit} className="mt-6 space-y-4">
          {[
            ["name", "Name", "text", "name"],
            ["email", "Email", "email", "email"],
            ["phone_number", "Phone number including country code", "tel", "tel"],
            ["password", "Password", "password", "new-password"],
          ].map(([name, label, type, complete]) => (
            <div key={name}>
              <label htmlFor={name} className="plush-label">{label}</label>
              <input id={name} name={name} type={type} autoComplete={complete} className="auth-input"
                required minLength={name === "password" ? 8 : undefined}
                maxLength={name === "name" ? 150 : undefined}
                aria-invalid={Boolean(fields[name])}
                aria-describedby={fields[name] ? `${name}-error` : name === "phone_number" ? "phone-help" : undefined} />
              {name === "phone_number" && <p id="phone-help" className="text-sm text-slate-600">For example, +233241234567 or 0241234567 in Ghana.</p>}
              {fields[name] && <p role="alert" id={`${name}-error`} className="text-sm text-rose-700">{fields[name]}</p>}
            </div>
          ))}
          <div>
            <label htmlFor="gender" className="plush-label">Gender (optional)</label>
            <select className="auth-input" id="gender" name="gender">
              <option value="">Prefer not to say</option>
              <option value="male">Male</option>
              <option value="female">Female</option>
            </select>
          </div>
          <button type="submit" className="auth-button w-full" disabled={busy}>{busy ? "Creating account…" : "Sign up"}</button>
        </form>
        <Link to={`/login?next=${encodeURIComponent(next)}`} className="plush-nav-link mt-4 inline-block">Log in</Link>
      </section>
    </main>
  );
}
