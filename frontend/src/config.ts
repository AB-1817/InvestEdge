/**
 * Single source of runtime configuration. The API origin comes from VITE_API_URL only.
 * Production builds without it are a configuration error (shown by the app), not a silent
 * fallback to localhost.
 */
const raw = import.meta.env.VITE_API_URL?.trim();

export const configError: string | null =
  raw || import.meta.env.DEV ? null : "VITE_API_URL was not set when this build was created, so the app cannot reach its API.";

export const API_URL: string = (raw || "http://localhost:8000").replace(/\/+$/, "");

export const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL;
export const SUPABASE_ANON_KEY = import.meta.env.VITE_SUPABASE_ANON_KEY;
export const authConfigured = Boolean(SUPABASE_URL && SUPABASE_ANON_KEY);
