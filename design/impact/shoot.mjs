// Pictures of both designs, on desktop and phone.
import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
const { chromium } = createRequire(new URL("../../web/package.json", import.meta.url))("@playwright/test");
const here = (p) => new URL(p, import.meta.url);
mkdirSync(here("shots/"), { recursive: true });
const browser = await chromium.launch({ channel: "chrome" });
const sizes = {
  desktop: { viewport: { width: 1366, height: 768 } },
  phone: { viewport: { width: 360, height: 780 }, isMobile: true, deviceScaleFactor: 2 },
  dark: { viewport: { width: 1366, height: 768 }, colorScheme: "dark" },
};
for (const [size, o] of Object.entries(sizes)) {
  const page = await (await browser.newContext(o)).newPage();
  page.on("pageerror", (e) => console.log(size, e.message));
  for (const name of ["a", "b"]) {
    await page.goto(here(`${name}.html`).href);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (wide > 0) console.log(`${name} ${size} is ${wide}px too wide`);
    await page.screenshot({ path: fileURLToPath(here(`shots/${name}-${size}.png`)), fullPage: true });
  }
}
await browser.close();
