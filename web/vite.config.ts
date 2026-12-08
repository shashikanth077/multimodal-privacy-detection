/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv, type Plugin } from "vite";

/**
 * The storage static website cannot send HTTP headers, so the Content-Security-Policy and
 * referrer policy are injected as <meta> tags into the built index.html (production build only;
 * the dev server needs inline scripts for hot reload). connect-src allows only the API origin.
 * Not settable via <meta>: frame-ancestors, X-Content-Type-Options (residual risk, D-011).
 */
function securityMeta(apiUrl: string): Plugin {
  const apiOrigin = new URL(apiUrl).origin;
  const csp = [
    "default-src 'self'",
    `connect-src 'self' ${apiOrigin}`,
    "img-src 'self' blob: data:",
    "style-src 'self' 'unsafe-inline'",
    "script-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'none'",
  ].join("; ");
  return {
    name: "ppc-security-meta",
    apply: "build",
    transformIndexHtml: () => [
      { tag: "meta", attrs: { "http-equiv": "Content-Security-Policy", content: csp }, injectTo: "head-prepend" },
      { tag: "meta", attrs: { name: "referrer", content: "no-referrer" }, injectTo: "head-prepend" },
    ],
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const apiUrl = env.VITE_API_URL || process.env.VITE_API_URL || "http://localhost:8000";
  return {
    plugins: [react(), securityMeta(apiUrl)],
    test: {
      environment: "jsdom",
      globals: true,
      setupFiles: ["./src/setupTests.ts"],
      exclude: ["e2e/**", "node_modules/**"],
    },
  };
});
