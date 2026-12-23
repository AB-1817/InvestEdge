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

/** Operator details shown in the legal pages. Unset values leave the page marked as incomplete. */
export const LEGAL = {
  OPERATOR_NAME: import.meta.env.VITE_OPERATOR_NAME,
  CONTACT_EMAIL: import.meta.env.VITE_CONTACT_EMAIL,
  GRIEVANCE_OFFICER: import.meta.env.VITE_GRIEVANCE_OFFICER,
  JURISDICTION: import.meta.env.VITE_JURISDICTION,
  LEGAL_DATE: import.meta.env.VITE_LEGAL_DATE,
} as const;
