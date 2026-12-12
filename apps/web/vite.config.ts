import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import { cspMeta } from "./vite-csp";
import { i18nSplit } from "./vite-i18n-split";

export default defineConfig({
  plugins: [react(), i18nSplit(), cspMeta()],
  test: {
    setupFiles: ["./src/test-setup.ts"],
    // Playwright specs live in tests/e2e and run via `npm run test:e2e`, not vitest.
    exclude: ["**/node_modules/**", "**/dist/**", "tests/e2e/**"],
  },
  build: {
    // Old Android WebViews (e.g. Chrome 83 on API 30 devices) cannot parse ??= / ||= / &&=; transpile for Chrome 80+.
    target: ["chrome80", "safari13"],
    // Generate maps for PostHog upload without advertising them in served bundles.
    sourcemap: "hidden",
  },
  server: {
    proxy: {
      "/api": {
        target: process.env.VITE_API_URL || "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
