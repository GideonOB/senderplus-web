import { useEffect, useState } from "react";
import { apiFetch } from "../api";
import { useAuth } from "../authContext";

export const STATUS_POLL_MS = 30000;
export const MAX_POLL_MS = 120000;

export function pollingDelay(failures) {
  return Math.min(STATUS_POLL_MS * 2 ** failures, MAX_POLL_MS);
}

export function useDeliveryRequest(path, { poll = false, publicRequest = false } = {}) {
  const auth = useAuth();
  const token = publicRequest ? null : auth.token;
  const subject = publicRequest ? null : auth.userId;
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (!path || (!publicRequest && !token)) return;
    let stopped = false;
    let running = false;
    let failures = 0;
    let timer;
    let controller;
    const visible = () => !document.hidden && navigator.onLine;

    function schedule(delay) {
      if (poll && !stopped && visible()) timer = setTimeout(load, delay);
    }

    async function load() {
      clearTimeout(timer);
      if (stopped || running || (poll && !visible())) return;
      running = true;
      controller = new AbortController();
      const deadline = setTimeout(() => controller.abort(), 15000);
      let status = 0;
      let data;
      try {
        const response = await apiFetch(path, {
          signal: controller.signal, cache: "no-store", credentials: "omit",
        }, token, subject);
        status = response.status;
        if (response.ok) data = await response.json();
      } catch (error) {
        status = error.status || 0;
      } finally {
        clearTimeout(deadline);
        running = false;
      }
      if (stopped) return;
      const transient = status === 0 || status === 429 || status >= 500;
      failures = transient ? failures + 1 : 0;
      setResult((previous) => {
        const same = previous?.path === path && previous.token === token && previous.subject === subject;
        const reuse = poll && transient && same && previous.data;
        return { path, token, subject, attempt, status, data: reuse || data, stale: Boolean(reuse) };
      });
      if (![401, 403, 404].includes(status)) schedule(pollingDelay(failures));
    }

    function connectivity() {
      clearTimeout(timer);
      if (visible()) void load();
      else setResult(previous => previous?.path === path && previous.token === token && previous.data
        ? { ...previous, stale: true } : previous);
    }

    if (poll) {
      document.addEventListener("visibilitychange", connectivity);
      window.addEventListener("online", connectivity);
      window.addEventListener("offline", connectivity);
    }
    void load();
    return () => {
      stopped = true;
      clearTimeout(timer);
      controller?.abort();
      document.removeEventListener("visibilitychange", connectivity);
      window.removeEventListener("online", connectivity);
      window.removeEventListener("offline", connectivity);
    };
  }, [path, token, subject, attempt, poll, publicRequest]);

  const same = path && result?.path === path && result.token === token && result.subject === subject;
  return { result: same && (poll || result.attempt === attempt) ? result : null, retry: () => setAttempt((value) => value + 1) };
}
