// The working version: every rule on, one off and two off, on desktop and phone.
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
const { chromium } = createRequire(new URL("../../web/package.json", import.meta.url))("@playwright/test");
const here = (p) => new URL(p, import.meta.url);
const browser = await chromium.launch({ channel: "chrome" });
const sizes = {
  desktop: { viewport: { width: 1366, height: 768 } },
  phone: { viewport: { width: 360, height: 780 }, isMobile: true, deviceScaleFactor: 2 },
};
const states = { "all-on": "", "one-off": "?month=2026-09&off=source_hv0005", "two-off": "?month=2026-09&off=congestion_075,airport_200" };
for (const [size, o] of Object.entries(sizes)) {
  const page = await (await browser.newContext(o)).newPage();
  page.on("pageerror", (e) => console.log(size, e.message));
  for (const [name, q] of Object.entries(states)) {
    await page.goto(here(`simulator.html${q}`).href);
    await page.waitForTimeout(400);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (wide > 0) console.log(`${name} ${size} is ${wide}px too wide`);
    await page.screenshot({ path: fileURLToPath(here(`shots/${name}-${size}.png`)), fullPage: name !== "all-on" });
  }
}
await browser.close();
