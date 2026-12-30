import { defineConfig } from "@playwright/test";

// SITE=https://… tests the live site instead of the one on this computer.
const site = process.env.SITE ?? "http://127.0.0.1:4173";

// Uses the Chrome already on this computer, so nothing else is downloaded.
export default defineConfig({
  testDir: "tests",
  workers: 2,
  fullyParallel: true,
  reporter: "line",
  timeout: 30_000,
  use: { baseURL: site, channel: "chrome" },
  ...(process.env.SITE ? {} : { webServer: { command: "node serve.mjs", url: "http://127.0.0.1:4173", reuseExistingServer: true } }),
  projects: [
    { name: "laptop", use: { viewport: { width: 1366, height: 768 } } },
    {
      name: "phone",
      use: { viewport: { width: 360, height: 740 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 },
    },
  ],
});
