import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiFetch, isUnavailable } from "./api";

function mockFetch(status: number, body: unknown, headers: Record<string, string> = {}) {
  const fn = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status, headers }));
  vi.stubGlobal("fetch", fn);
  return fn;
}

afterEach(() => vi.restoreAllMocks());

describe("apiFetch", () => {
  it("calls the configured API origin and parses JSON", async () => {
    const fn = mockFetch(200, { ok: 1 });
    await expect(apiFetch("/api/x")).resolves.toEqual({ ok: 1 });
    expect(fn.mock.calls[0]![0]).toBe("http://api.test/api/x");
  });

  it("sends a JSON body with a content type", async () => {
    const fn = mockFetch(200, {});
    await apiFetch("/api/x", { method: "POST", body: { a: 1 } });
    const init = fn.mock.calls[0]![1] as RequestInit;
    expect(init.body).toBe('{"a":1}');
    expect((init.headers as Headers).get("Content-Type")).toBe("application/json");
  });

  it("surfaces an unavailable payload carried in an error detail", async () => {
    const detail = { status: "unavailable", as_of: "2026-01-01T00:00:00Z", source: "yfinance" };
    mockFetch(503, { detail }, { "x-request-id": "req-1" });
    const err = await apiFetch("/api/x").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).unavailable?.source).toBe("yfinance");
    expect((err as ApiError).requestId).toBe("req-1");
  });

  it("turns validation errors into a readable message", async () => {
    mockFetch(422, { detail: [{ loc: ["body", "symbol"], msg: "bad symbol" }] });
    await expect(apiFetch("/api/x")).rejects.toThrow("symbol: bad symbol");
  });

  it("reports a network failure as status 0", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("down")));
    const err = (await apiFetch("/api/x").catch((e: unknown) => e)) as ApiError;
    expect(err.status).toBe(0);
  });
});

describe("isUnavailable", () => {
  it("only matches the unavailable status", () => {
    expect(isUnavailable({ status: "unavailable" })).toBe(true);
    expect(isUnavailable({ status: "ok" })).toBe(false);
    expect(isUnavailable(null)).toBe(false);
  });
});
