import { API_URL } from "./config";
import { getAccessToken, supabase } from "./auth";

/** What the backend sends when real data cannot be produced. Never rendered as a number. */
export interface Unavailable {
  status: "unavailable";
  as_of: string;
  source: string;
  reason?: string;
}

export function isUnavailable(x: unknown): x is Unavailable {
  return typeof x === "object" && x !== null && (x as { status?: unknown }).status === "unavailable";
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly unavailable: Unavailable | null = null,
    public readonly requestId: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function describe(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (isUnavailable(detail)) return `Data unavailable (${detail.source}${detail.reason ? `: ${detail.reason}` : ""})`;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string; loc?: unknown[] };
    return first.msg ? `${(first.loc ?? []).slice(1).join(".")}${first.loc ? ": " : ""}${first.msg}` : `Request failed (${status})`;
  }
  return `Request failed (${status})`;
}

export interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  signal?: AbortSignal;
}

/** The only function that talks to the API. Adds the user's JWT, parses JSON, normalises errors. */
export async function apiFetch<T>(path: string, { body, headers, ...init }: RequestOptions = {}): Promise<T> {
  const token = await getAccessToken();
  const h = new Headers(headers);
  if (token) h.set("Authorization", `Bearer ${token}`);
  if (body !== undefined) h.set("Content-Type", "application/json");

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers: h, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, "Cannot reach the server. Check your connection and try again.");
  }

  const requestId = res.headers.get("x-request-id");
  let payload: unknown = null;
  const text = await res.text();
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = null;
    }
  }

  if (res.status === 401 && supabase) void supabase.auth.signOut();
  if (!res.ok) {
    const detail = (payload as { detail?: unknown } | null)?.detail;
    throw new ApiError(res.status, describe(detail, res.status), isUnavailable(detail) ? detail : null, requestId);
  }
  // A 200 can still say "unavailable"; callers decide how to render it via isUnavailable().
  return payload as T;
}
