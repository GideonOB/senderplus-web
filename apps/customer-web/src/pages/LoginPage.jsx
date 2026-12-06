import React, { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../authContext";
import { getSafeNextPath } from "../authRedirect";

const LoginPage = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const next = getSafeNextPath(searchParams.get("next"));
  const { signin, provider } = useAuth();
  const usesSupabase = provider === "supabase";
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const onSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const data = await signin({ username: identifier, password });
      if (data.requires_otp) {
        navigate("/confirm", {
          state: {
            email: data.email || identifier,
            purpose: "signin_device",
            challenge_token: data.challenge_token,
            next,
          },
        });
        return;
      }
      navigate(next, { replace: true });
    } catch (err) {
      if (err.code === "account_link_required") {
        navigate("/link-account");
        return;
      }
      setError(err.message || "Sign in failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-shell">
      <div className="auth-orb auth-orb--blue" aria-hidden="true" />
      <div className="auth-orb auth-orb--pink" aria-hidden="true" />
      <div className="auth-orb auth-orb--violet" aria-hidden="true" />

      <div className="auth-card w-full max-w-md p-7 md:p-9">
        <p className="auth-kicker">Sender+</p>
        <h1 className="text-3xl font-bold text-slate-900">Welcome back</h1>
        <p className="mt-2 text-sm text-slate-600">
          Sign in to access your delivery dashboard and track every package in real time.
        </p>

        {error && (
          <div className="mt-5 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
            {error}
            {!usesSupabase && <p className="mt-2 text-xs text-rose-800/90">
              Tip: if this is your first login on this browser, complete email code verification after submitting.
            </p>}
          </div>
        )}

        <form onSubmit={onSubmit} className="mt-6 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-500" htmlFor="identifier">
              {usesSupabase ? "Email" : "Username or email"}
            </label>
            <input
              id="identifier"
              className="auth-input"
              type={usesSupabase ? "email" : "text"}
              autoComplete="username"
              placeholder={usesSupabase ? "name@example.com" : "username or name@example.com"}
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              required
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-500" htmlFor="password">
              Password
            </label>
            <input
              id="password"
              className="auth-input"
              type="password"
              autoComplete="current-password"
              placeholder="Enter your password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          <button type="submit" disabled={loading} className="auth-button w-full">
            {loading ? "Signing in..." : "Log In"}
          </button>
        </form>

        {usesSupabase && <Link to="/forgot-password" className="plush-nav-link mt-4 inline-block">Forgot password?</Link>}
        <p className="mt-5 text-sm text-slate-600">
          New here?{" "}
          <Link to={`/signup?next=${encodeURIComponent(next)}`} className="font-semibold text-sky-600 transition hover:text-sky-500">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
};

export default LoginPage;
