import { defineConfig, devices } from "@playwright/test";
import { fileURLToPath } from "node:url";
const externalBaseURL = process.env.PLAYWRIGHT_BASE_URL;
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH;
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  retries: 0,
  reporter: "list",
  use: {
    baseURL: externalBaseURL ?? "http://127.0.0.1:8765",
    trace: "retain-on-failure",
    ...(executablePath ? { launchOptions: { executablePath } } : {}),
  },
  webServer: externalBaseURL
    ? undefined
    : {
        command:
          "uv run uvicorn apps.api.app.main:app --host 127.0.0.1 --port 8765 --proxy-headers --forwarded-allow-ips=127.0.0.1",
        cwd: fileURLToPath(new URL("../../", import.meta.url)),
        url: "http://127.0.0.1:8765/health/ready",
        env: { AGENT_MODE: "fixture" },
        reuseExistingServer: false,
        timeout: 60000,
      },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    {
      name: "mobile",
      use: { ...devices["iPhone 13"], defaultBrowserType: "chromium" },
    },
  ],
});
