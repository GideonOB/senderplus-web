import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiFetch } from "../api";
import { useAuth } from "../authContext";
import { getSupabaseClient } from "../auth/supabaseClient";

async function post(path, payload, legacyToken) {
  const response = await apiFetch(path, {
    method: "POST",
    credentials: "omit",
    headers: {
      "Content-Type": "application/json",
      ...(legacyToken && { Authorization: `Token ${legacyToken}` }),
    },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || "Could not verify this account. Check your details and try again.");
  return data;
}

export default function LinkAccountPage() {
  const { errorCode, refreshProfile, logout } = useAuth();
  const navigate = useNavigate();
  const [challenge, setChallenge] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const { data, error } = await getSupabaseClient().auth.getSession();
      const session = data?.session;
      if (error || !session || (challenge && challenge.subject !== session.user.id)) {
        throw new Error("Sign in to the confirmed Sender+ account and start again.");
      }
      if (!challenge) {
        const result = await post("/auth/signin", { email: session.user.email, password: form.get("password") });
        if (!result.requires_otp || !result.challenge_token) throw new Error("Could not start email verification.");
        setChallenge({ token: result.challenge_token, email: result.email, subject: session.user.id });
        return;
      }
      const proof = await post("/auth/verify-code", {
        email: challenge.email, code: form.get("code"),
        purpose: "signin_device", challenge_token: challenge.token,
      });
      await post("/auth/link-supabase", { access_token: session.access_token }, proof.token);
      await refreshProfile();
      navigate("/home", { replace: true });
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-card w-full max-w-md space-y-4 p-7">
        <h1 className="text-2xl font-bold">Link an existing customer account</h1>
        {errorCode === "account_link_required" ? (
          <>
            <p>This keeps your deliveries and profile. Verify your old password and email code, then use your new sign-in. Staff accounts require an administrator.</p>
            {error && <p role="alert" className="text-rose-700">{error}</p>}
            <form key={challenge ? "code" : "password"} onSubmit={submit} className="space-y-4">
              {challenge ? (
                <label className="block">Verification code from your email
                  <input name="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" className="auth-input" required />
                </label>
              ) : (
                <label className="block">Previous Sender+ password
                  <input name="password" type="password" autoComplete="current-password" className="auth-input" required />
                </label>
              )}
              <button type="submit" disabled={busy} className="auth-button w-full">
                {busy ? "Please wait…" : challenge ? "Verify and link account" : "Send verification code"}
              </button>
            </form>
            {challenge && <button type="button" disabled={busy} className="plush-nav-link" onClick={() => { setChallenge(null); setError(""); }}>Start again</button>}
          </>
        ) : <p>Sign in with your confirmed Sender+ account to check whether linking is needed.</p>}
        <Link to="/login" className="plush-nav-link block" onClick={() => { void logout().catch(() => {}); }}>Back to sign-in</Link>
      </section>
    </main>
  );
}
