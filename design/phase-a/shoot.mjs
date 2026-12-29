// Pictures of the designs, on desktop and phone.
import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";
import { pathToFileURL } from "node:url";
const { chromium } = createRequire(new URL("../../web/package.json", import.meta.url))("@playwright/test");
const here = (p) => new URL(p, import.meta.url);
mkdirSync(here("shots/"), { recursive: true });
const browser = await chromium.launch({ channel: "chrome" });
for (const [size, o] of Object.entries({ desktop: { viewport: { width: 1366, height: 768 } }, phone: { viewport: { width: 360, height: 780 }, isMobile: true, deviceScaleFactor: 1.5 } })) {
  const page = await (await browser.newContext(o)).newPage();
  for (const name of ["impact", "charge", "repair", "monitor-data"]) {
    await page.goto(here(`${name}.html`).href);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (wide > 0) console.log(`${name} ${size} is ${wide}px too wide`);
    const path = here(`shots/${name}-${size}.png`).pathname.slice(1).replaceAll("%20", " ");
    await page.screenshot({ path, fullPage: true });
  }
}
await browser.close();
