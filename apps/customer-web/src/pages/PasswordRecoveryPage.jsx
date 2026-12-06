import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { getRecoveryClient } from "../auth/supabaseClient";

const INVALID_LINK = "This link is invalid, expired, already used, or was opened in a different browser. Request a fresh link in this browser and open it here.";

export default function PasswordRecoveryPage({ callback = false }) {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [state, setState] = useState(callback ? "checking" : "request");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [initialParams] = useState(params);
  const exchange = useRef(null);

  useEffect(() => {
    if (!callback) return;
    let active = true;
    const code = initialParams.get("code");
    const flowId = initialParams.get("sb_flow_id");
    exchange.current ??= (async () => {
      if (!code || initialParams.has("error") || initialParams.has("error_code")) return false;
      const { data, error } = await getRecoveryClient().auth.exchangeCodeForSession(code, flowId ? { flowId } : undefined);
      return !error && data.redirectType === "recovery" && Boolean(data.session);
    })();
    exchange.current.catch(() => false).then((valid) => {
      if (!active) return;
      navigate("/auth/recovery", { replace: true });
      setState(valid ? "password" : "invalid");
    });
    return () => { active = false; };
  }, [callback, initialParams, navigate]);

  async function submit(event) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setMessage("");
    if (state === "password" && fields.get("password") !== fields.get("confirm")) {
      setMessage("The passwords must match.");
      return;
    }
    setBusy(true);
    try {
      const { auth } = getRecoveryClient();
      if (state === "request") {
        const result = await auth.resetPasswordForEmail(fields.get("email").trim(), {
          redirectTo: `${window.location.origin}/auth/recovery`,
        });
        if (result.error && (result.error.status >= 500 || !result.error.status)) {
          setMessage("Could not request a link right now. Try again in a few minutes.");
        } else {
          setState("sent");
        }
      } else {
        const { error } = await auth.updateUser({ password: fields.get("password") });
        if (error) {
          if ([401, 403].includes(error.status) || error.code === "session_not_found") setState("invalid");
          else setMessage(error.message || "Could not update the password. Try again.");
          return;
        }
        setState("done");
        await auth.signOut({ scope: "local" }).catch(() => {});
      }
    } catch {
      setMessage("Could not connect. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-card w-full max-w-md space-y-4 p-7">
        <h1 className="text-2xl font-bold">{callback ? "Set a new password" : "Forgot password"}</h1>
        {state === "checking" && <p role="status">Checking your recovery link…</p>}
        {state === "invalid" && <p role="alert">{INVALID_LINK}</p>}
        {state === "sent" && <p role="status">If an account can receive a reset email, a link will arrive shortly. Open it in this browser.</p>}
        {state === "done" && <p role="status">Password updated. Sign in with your new password.</p>}
        {message && <p role="alert" className="text-rose-700">{message}</p>}
        {["request", "password"].includes(state) && (
          <form onSubmit={submit} className="space-y-4">
            {state === "request" ? (
              <label className="block">Email
                <input name="email" type="email" autoComplete="email" className="auth-input" required />
              </label>
            ) : (
              <>
                <label className="block">New password
                  <input name="password" type="password" autoComplete="new-password" minLength={8} className="auth-input" required />
                </label>
                <label className="block">Confirm new password
                  <input name="confirm" type="password" autoComplete="new-password" minLength={8} className="auth-input" required />
                </label>
              </>
            )}
            <button type="submit" className="auth-button w-full" disabled={busy}>
              {busy ? "Please wait…" : state === "request" ? "Send reset link" : "Update password"}
            </button>
          </form>
        )}
        <div className="flex flex-wrap gap-4">
          {(state === "invalid" || state === "password") && <Link to="/forgot-password" className="plush-nav-link">Request a fresh link</Link>}
          {state === "sent" && <button type="button" className="plush-nav-link" onClick={() => setState("request")}>Request another link</button>}
          <Link to="/login" className="plush-nav-link">Back to sign-in</Link>
        </div>
      </section>
    </main>
  );
}
