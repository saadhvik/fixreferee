import { defineConfig } from "@playwright/test";

// Uses the Chrome already on this computer, so nothing else is downloaded.
export default defineConfig({
  testDir: "tests",
  workers: 2,
  fullyParallel: true,
  reporter: "line",
  timeout: 30_000,
  use: { baseURL: "http://127.0.0.1:4173", channel: "chrome" },
  webServer: { command: "node serve.mjs", url: "http://127.0.0.1:4173", reuseExistingServer: true },
  projects: [
    { name: "laptop", use: { viewport: { width: 1366, height: 768 } } },
    {
      name: "phone",
      use: { viewport: { width: 360, height: 740 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 },
    },
  ],
});
