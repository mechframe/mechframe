// Playwright for the kernel's end-to-end tests (K4 contract §7) and each
// module's (`modules/<id>/tests/e2e/`, the owner's OK, 2026-11-21): Chromium,
// against the harness with its test support and the built web app
// (`python -m harness.e2e`). Run `npm run build`, then `npm run e2e`, with
// TEST_DATABASE_URL pointing at a Postgres server's admin URL. Locally before
// each push; in CI on main's pushes, weekly and by hand (.github/workflows/e2e.yml).
import { defineConfig, devices } from "@playwright/test";

const port = Number(process.env.E2E_PORT ?? "8765");
const python = process.env.E2E_PYTHON ?? (process.platform === "win32" ? ".venv\\Scripts\\python.exe" : "python");

const IGNORED = ["modules/_*/**", "**/node_modules/**", ".claude/**"];
// The specs that use the site's one Stripe connection (harness.stripe_fake):
// payments' disconnects it to measure its board, so the Marketplace's run after.
const PAYMENTS = ["modules/payments/tests/e2e/**/*.spec.ts"];
// downloads' Resend download links on Orders pays through it too (decision 0089), and the beat store,
// and a chargeback needs a sale.
const MARKETPLACE = [
  "modules/shop/tests/e2e/**/*.spec.ts",
  "modules/downloads/tests/e2e/order-actions.spec.ts",
  "modules/licensing/tests/e2e/store.spec.ts",
  "modules/chargebacks/tests/e2e/**/*.spec.ts",
];
const chrome = { ...devices["Desktop Chrome"] };

export default defineConfig({
  testDir: ".",
  testMatch: ["kernel/tests/e2e/**/*.spec.ts", "modules/*/tests/e2e/**/*.spec.ts"],
  testIgnore: IGNORED,
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  reporter: "list",
  use: { baseURL: `http://localhost:${String(port)}`, trace: "retain-on-failure" },
  projects: [
    { name: "chromium", use: chrome, testIgnore: [...IGNORED, ...PAYMENTS, ...MARKETPLACE] },
    { name: "payments", use: chrome, testMatch: PAYMENTS },
    // After payments' (`--no-deps` runs them alone), alongside the rest.
    { name: "marketplace", use: chrome, testMatch: MARKETPLACE, dependencies: ["payments"] },
  ],
  // The second is the site that offers light and dark (kernel/tests/e2e/color-scheme.spec.ts).
  webServer: [false, true].map((bothThemes) => {
    const at = bothThemes ? port + 1 : port;
    return {
      command: `"${python}" -m harness.e2e`, // quoted: an interpreter's path may hold spaces (cubic on #79)
      url: `http://localhost:${String(at)}/api/kernel/health`,
      // Never a server already running: each run starts its own on a fresh database (cubic on #79).
      reuseExistingServer: false,
      timeout: 120_000,
      env: { E2E_PORT: String(at), E2E_BOTH_THEMES: bothThemes ? "1" : "0" },
    };
  }),
});
