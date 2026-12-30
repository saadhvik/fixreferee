// Measures the built site on a slowed-down Chrome, and writes ../results/web/speed.json.
// The settings are Lighthouse's for a mid-range phone on slow 4G: processor 4 times slower,
// 1.6 Mbps and 150 ms a trip. It is a stand-in, not a real phone, and not the live site.
import { mkdirSync, writeFileSync } from "node:fs";
import { chromium } from "@playwright/test";

const RUNS = 15;
const SITE = process.env.SITE ?? "http://127.0.0.1:4173";
const PAGES = {
  home: "/",
  round: "/play/3/",
  fixes: "/fixes/",
  impact: "/impact/",
  monitor: "/monitor/",
  fix: "/fixes/c05-claude-opus-5-6/",
};
const middle = (xs) => xs.toSorted((a, b) => a - b)[Math.floor(xs.length / 2)];
const sum = (xs) => ({ median: middle(xs), worst: Math.max(...xs) });

const browser = await chromium.launch({ channel: "chrome" });
const out = { browser: browser.version(), runs: RUNS, processor_slower: 4, mbps: 1.6, round_trip_ms: 150, pages: {} };
for (const [name, path] of Object.entries(PAGES)) {
  const got = [];
  for (let i = 0; i < RUNS; i++) {
    const context = await browser.newContext({
      viewport: { width: 360, height: 740 },
      isMobile: true,
      hasTouch: true,
      deviceScaleFactor: 2,
    });
    const page = await context.newPage();
    const cdp = await context.newCDPSession(page);
    await cdp.send("Network.enable");
    await cdp.send("Network.emulateNetworkConditions", {
      offline: false,
      latency: 150,
      downloadThroughput: 200_000,
      uploadThroughput: 93_750,
    });
    await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
    let bytes = 0;
    let scripts = 0;
    const kinds = new Map();
    cdp.on("Network.responseReceived", (e) => kinds.set(e.requestId, e.type));
    cdp.on("Network.loadingFinished", (e) => {
      bytes += e.encodedDataLength;
      if (kinds.get(e.requestId) === "Script") scripts += e.encodedDataLength;
    });
    await page.addInitScript(() => {
      window.seen = { lcp: 0, cls: 0, press: 0 };
      new PerformanceObserver((l) => l.getEntries().forEach((e) => (window.seen.lcp = e.startTime))).observe({
        type: "largest-contentful-paint",
        buffered: true,
      });
      new PerformanceObserver((l) =>
        l.getEntries().forEach((e) => e.hadRecentInput || (window.seen.cls += e.value)),
      ).observe({ type: "layout-shift", buffered: true });
      new PerformanceObserver((l) =>
        l.getEntries().forEach((e) => (window.seen.press = Math.max(window.seen.press, e.duration))),
      ).observe({ type: "event", durationThreshold: 16, buffered: true });
    });
    await page.goto(SITE + path, { waitUntil: "networkidle" });
    const loaded = { bytes, scripts };
    if (name === "home" || name === "round") {
      await page.getByRole("button", { name: "Approve" }).tap();
      await page.getByText("Written by").waitFor();
    }
    if (name === "impact") await page.getByRole("switch", { name: /HV0005/ }).tap();
    if (name === "fixes") {
      // A real key press, because setting the value from code isn't an interaction.
      await page.getByLabel("The fix is").focus();
      await page.keyboard.press("b");
      await page.getByText("Showing 16 of").waitFor();
    }
    await page.waitForTimeout(500);
    got.push({ ...(await page.evaluate(() => window.seen)), ...loaded });
    await context.close();
  }
  out.pages[name] = {
    largest_paint_ms: sum(got.map((g) => Math.round(g.lcp))),
    layout_shift: sum(got.map((g) => Number(g.cls.toFixed(4)))),
    press_to_paint_ms: ["fix", "monitor"].includes(name) ? null : sum(got.map((g) => g.press)),
    total_kb: Math.round(middle(got.map((g) => g.bytes)) / 1024),
    script_kb: Math.round(middle(got.map((g) => g.scripts)) / 1024),
  };
}
await browser.close();
mkdirSync("../results/web", { recursive: true });
writeFileSync("../results/web/speed.json", `${JSON.stringify(out, null, 1)}\n`);
console.log(JSON.stringify(out, null, 1));
