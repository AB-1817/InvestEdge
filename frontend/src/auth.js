import { createClient } from "@supabase/supabase-js";

const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL;
const SUPABASE_ANON_KEY = import.meta.env.VITE_SUPABASE_ANON_KEY;
const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

export const authConfigured = Boolean(SUPABASE_URL && SUPABASE_ANON_KEY);
export const supabase = authConfigured ? createClient(SUPABASE_URL, SUPABASE_ANON_KEY) : null;

export async function getAccessToken() {
  if (!supabase) return null;
  const { data } = await supabase.auth.getSession();
  return data.session?.access_token ?? null;
}

// Adds the user's JWT to every request that targets our API. Components keep calling fetch() unchanged.
export function installAuthFetch() {
  if (window.__authFetchInstalled) return;
  window.__authFetchInstalled = true;
  const original = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input.url;
    if (!url.startsWith(API_URL)) return original(input, init);
    const token = await getAccessToken();
    const headers = new Headers(init.headers || (typeof input !== "string" ? input.headers : undefined));
    if (token && !headers.has("Authorization")) headers.set("Authorization", `Bearer ${token}`);
    const res = await original(input, { ...init, headers });
    if (res.status === 401 && supabase) supabase.auth.signOut();
    return res;
  };
}
