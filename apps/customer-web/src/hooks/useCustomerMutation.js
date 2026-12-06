import { useEffect, useRef, useState } from "react";
import { apiFetch } from "../api";
import { useAuth } from "../authContext";

export function useCustomerMutation() {
  const { token, userId } = useAuth();
  const active = useRef(null);
  const pending = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [fields, setFields] = useState({});
  const signedIn = Boolean(token);
  useEffect(() => () => active.current?.abort(), [signedIn, userId]);

  async function send(path, { method = "POST", data, done } = {}) {
    if (active.current || !token) return;
    const body = data === undefined ? undefined : JSON.stringify(data);
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setError("");
    setFields({});
    try {
      if (method === "POST") {
        if (pending.current && (pending.current.path !== path || pending.current.body !== body)) {
          setError("A previous request is unconfirmed. Restore its details and retry before submitting changes.");
          return;
        }
        pending.current ??= { path, body, key: crypto.randomUUID() };
      }
      const headers = {
        ...(body !== undefined && { "Content-Type": "application/json" }),
        ...(method === "POST" && { "Idempotency-Key": pending.current.key }),
      };
      const response = await apiFetch(path, {
        method, body, headers, credentials: "omit",
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]),
      }, token, userId);
      const payload = await response.json().catch(() => null);
      if (controller.signal.aborted) return;
      if (!response.ok) {
        if ([400, 404, 409, 410, 429].includes(response.status)) pending.current = null;
        if (response.status === 400) setFields(payload || {});
        setError(typeof payload?.detail === "string" ? payload.detail
          : response.status === 400 ? "Check the highlighted details and try again."
          : "Could not complete the request. Try again.");
        return;
      }
      pending.current = null;
      done?.(payload);
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure.status === 401
        ? "Sign in again to continue." : "Connection interrupted. Retry this request when you are back online.");
    } finally {
      active.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return { send, busy, error, fields };
}
