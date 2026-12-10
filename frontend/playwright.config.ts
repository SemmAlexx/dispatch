import { defineConfig } from "@playwright/test";
import { fileURLToPath } from "node:url";
const root = fileURLToPath(new URL("../", import.meta.url));
export default defineConfig({
  testDir: "./tests",
  workers: 1,
  retries: 0,
  timeout: 40000,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:8916",
    viewport: { width: 1440, height: 1050 },
    reducedMotion: "reduce",
    launchOptions: { chromiumSandbox: true },
  },
  webServer: {
    command: ".venv/bin/python scripts/browser_stack.py",
    cwd: root,
    url: "http://127.0.0.1:8916/api/health",
    reuseExistingServer: false,
    timeout: 30000,
  },
});
