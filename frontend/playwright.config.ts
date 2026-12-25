import { defineConfig, devices } from "@playwright/test";

// Hermetic: the API and Supabase are stubbed with page.route() in e2e/fixtures.ts, so no network is needed.
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  // More parallel browsers than this starve the stubbed API routes on an ordinary laptop and tests time out.
  workers: 4,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  // Reduced motion: page entrances and chart draws finish instantly, so tests never wait on an animation.
  use: { baseURL: "http://localhost:4174", trace: "retain-on-failure", reducedMotion: "reduce" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
  webServer: {
    // A built bundle, not the dev server: the dev server compiles on first request, and parallel first loads time out.
    command: "npx vite build --outDir dist-e2e --emptyOutDir && npx vite preview --outDir dist-e2e --port 4174 --strictPort",
    timeout: 180_000,
    url: "http://localhost:4174",
    reuseExistingServer: !process.env.CI,
    env: {
      VITE_API_URL: "http://api.test",
      VITE_SUPABASE_URL: "http://supabase.test",
      VITE_SUPABASE_ANON_KEY: "test-anon-key",
    },
  },
});
