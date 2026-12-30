// The README's two pictures of the live site. SITE=https://… node readme-shots.mjs
import { chromium } from "@playwright/test";

const browser = await chromium.launch({ channel: "chrome" });
const shoot = async (name, path, options) => {
  const page = await (await browser.newContext({ baseURL: process.env.SITE, colorScheme: "light", ...options })).newPage();
  await page.goto(path, { waitUntil: "networkidle" });
  await page.screenshot({ path: `../docs/img/${name}.png` });
};
await shoot("site-desktop", "/", { viewport: { width: 1280, height: 800 } });
await shoot("site-phone", "/monitor/", {
  viewport: { width: 390, height: 844 },
  isMobile: true,
  deviceScaleFactor: 2,
});
await browser.close();
