import { defineConfig, devices } from "@playwright/test";
import base from "./playwright.config";

// Phase 8: records the live-demo script (defence/demo-script.md) as a video for the offline
// fallback. Not a test of the app (that is e2e/); same servers as the E2E test, or set
// DEMO_WEB_URL to record against staging. Output: ../defence/build/video/ (git-ignored).
const remote = process.env.DEMO_WEB_URL;

export default defineConfig({
  testDir: "demo",
  timeout: 180_000,
  outputDir: "../defence/build/video",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: remote ?? base.use?.baseURL,
    viewport: { width: 1280, height: 720 },
    video: { mode: "on", size: { width: 1280, height: 720 } },
    trace: "off",
    launchOptions: { slowMo: 120 },
  },
  webServer: remote ? undefined : base.webServer,
});
