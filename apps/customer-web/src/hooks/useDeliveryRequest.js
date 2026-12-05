import { useEffect, useState } from "react";

import { apiFetch } from "../api";
import { useAuth } from "../authContext";

export function useDeliveryRequest(path) {
  const { token } = useAuth();
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (!path || !token) return;
    const controller = new AbortController();
    async function load() {
      let data;
      let status;
      try {
        const response = await apiFetch(path, { signal: controller.signal, cache: "no-store" }, token);
        status = response.status;
        if (response.ok) data = await response.json();
      } catch {
        status = 0;
      }
      if (!controller.signal.aborted) setResult({ path, token, attempt, status, data });
    }
    load();
    return () => controller.abort();
  }, [path, token, attempt]);

  // Hide earlier private results immediately when the account, request or retry changes.
  const isCurrent = path && token && result?.path === path && result.token === token && result.attempt === attempt;
  return { result: isCurrent ? result : null, retry: () => setAttempt((value) => value + 1) };
}
