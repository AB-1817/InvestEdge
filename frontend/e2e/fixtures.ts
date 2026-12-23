import { test as base, expect, type Page } from "@playwright/test";

const unavailable = (source: string) => ({ status: "unavailable", as_of: "2026-01-01T00:00:00Z", source });

/** Signed-in browser session plus stubbed API. Any API path not stubbed here answers "unavailable". */
export async function setup(page: Page, overrides: Record<string, unknown> = {}) {
  const session = {
    access_token: "test-token",
    refresh_token: "test-refresh",
    token_type: "bearer",
    expires_in: 3600,
    expires_at: Math.floor(Date.now() / 1000) + 3600,
    user: { id: "u1", email: "tester@example.com", aud: "authenticated", app_metadata: {}, user_metadata: {}, created_at: "2026-01-01T00:00:00Z" },
  };
  await page.addInitScript((s) => {
    localStorage.setItem("sb-supabase-auth-token", JSON.stringify(s));
    localStorage.setItem("investedge_onboarding_completed", "true");
  }, session);

  await page.route("http://supabase.test/**", (r) => r.fulfill({ status: 200, contentType: "application/json", body: "{}" }));
  await page.route("http://api.test/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path in overrides) {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(overrides[path]) });
    }
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(unavailable(path)) });
  });
}

export const test = base;
export { expect };
