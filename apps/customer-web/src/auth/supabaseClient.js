import { createClient } from "@supabase/supabase-js";

let client;
let recoveryClient;

function configuredClient(auth) {
  const url = import.meta.env.VITE_SUPABASE_URL;
  const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;
  if (!url || !key?.startsWith("sb_publishable_")) {
    throw new Error("Supabase sign-in requires VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY.");
  }
  return createClient(url, key, { auth: { flowType: "pkce", ...auth } });
}

export function getSupabaseClient() {
  client ??= configuredClient({
    persistSession: true, autoRefreshToken: true,
    detectSessionInUrl: (url, params) => url.pathname === "/auth/callback"
      && Boolean(params.access_token || params.error || params.error_description || params.error_code),
  });
  return client;
}

export function getRecoveryClient() {
  if (!recoveryClient) {
    // Share PKCE verifiers across tabs in this browser. The recovery session
    // itself is isolated from customer sign-in and lives only in memory.
    const memory = new Map();
    const isVerifier = (key) => key.endsWith("-code-verifier");
    recoveryClient = configuredClient({
      storageKey: "senderplus-recovery",
      persistSession: true,
      autoRefreshToken: false,
      detectSessionInUrl: false,
      storage: {
        getItem: (key) => isVerifier(key) ? localStorage.getItem(key) : memory.get(key) ?? null,
        setItem: (key, value) => isVerifier(key) ? localStorage.setItem(key, value) : memory.set(key, value),
        removeItem: (key) => isVerifier(key) ? localStorage.removeItem(key) : memory.delete(key),
      },
    });
  }
  return recoveryClient;
}
