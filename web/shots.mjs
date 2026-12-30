// Pictures of every round, before and after answering, and of Fixes.
import { mkdirSync } from "node:fs";
import { chromium } from "@playwright/test";

mkdirSync("shots", { recursive: true });
const browser = await chromium.launch({ channel: "chrome" });
const sizes = {
  laptop: { viewport: { width: 1366, height: 768 } },
  phone: { viewport: { width: 390, height: 844 }, isMobile: true, deviceScaleFactor: 2 },
};
for (const [size, options] of Object.entries(sizes)) {
  const page = await (
    await browser.newContext({ ...options, baseURL: "http://127.0.0.1:4173", reducedMotion: "reduce" })
  ).newPage();
  const shoot = (name, fullPage = true) => page.screenshot({ path: `shots/${name}-${size}.png`, fullPage });
  await page.goto("/");
  await shoot("home");
  for (const id of [1, 2, 3, 4, 5]) {
    await page.goto(id === 1 ? "/play/" : `/play/${id}/`);
    await shoot(`round-${id}-asked`);
    await page.getByRole("button", { name: "Approve" }).click();
    await page.getByText("Written by").waitFor();
    await shoot(`round-${id}-answered`);
  }
  for (const [name, path] of [
    ["score", "/play/score/"],
    ["fixes", "/fixes/"],
    ["impact", "/impact/"],
    ["impact-two-off", "/impact/?month=2026-09&off=congestion_075,airport_200"],
    ["monitor", "/monitor/"],
    ["data", "/monitor/data/"],
    ["fix", "/fixes/c05-claude-opus-5-6/"],
    ["reply", "/play/reply-3/"],
  ]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    await shoot(name, name !== "fixes");
  }
  // The same page, opened after the next check was due.
  await page.clock.setFixedTime(new Date("2027-01-20T12:00:00Z"));
  await page.goto("/monitor/");
  await shoot("monitor-overdue", false);
}
await browser.close();
