import { defineConfig, devices } from "@playwright/test";

// The same end-to-end test, run against a deployed environment instead of local servers:
//   E2E_WEB_URL=https://<storage>.z1.web.core.windows.net npm run e2e:staging
const WEB = process.env.E2E_WEB_URL;
if (!WEB) throw new Error("set E2E_WEB_URL to the deployed web app URL");

export default defineConfig({
  testDir: "e2e",
  timeout: 120_000, // the API scales to zero: the first request includes a cold start
  expect: { timeout: 90_000 },
  use: { baseURL: WEB, trace: "off" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
