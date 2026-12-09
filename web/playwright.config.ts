import { defineConfig, devices } from "@playwright/test";

// One end-to-end test of the main flow (CLAUDE.md): the real FastAPI app with the mock
// detector + the production web build (with its CSP meta tag), driven in Chromium.
const API = "http://localhost:8000";
const WEB = "http://localhost:4173";

export default defineConfig({
  testDir: "e2e",
  timeout: 30_000,
  use: { baseURL: WEB, trace: "off" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "cd .. && uv run uvicorn ppc.api.main:app --port 8000",
      url: `${API}/health`,
      // Optional: serve a model bundle (PPC_MODEL_DIR + PPC_POLICY_FILE) instead of the mock.
      env: {
        PPC_CORS_ORIGINS: WEB,
        PPC_HISTORY_DB: process.env.PPC_HISTORY_DB ?? "test-results/e2e-history.sqlite",
        ...(process.env.PPC_MODEL_DIR ? { PPC_MODEL_DIR: process.env.PPC_MODEL_DIR } : {}),
        ...(process.env.PPC_POLICY_FILE ? { PPC_POLICY_FILE: process.env.PPC_POLICY_FILE } : {}),
      },
      reuseExistingServer: !process.env.CI,
    },
    {
      command: "npm run build && npx vite preview --port 4173 --strictPort",
      url: WEB,
      env: { VITE_API_BASE_URL: API },
      reuseExistingServer: !process.env.CI,
    },
  ],
});
