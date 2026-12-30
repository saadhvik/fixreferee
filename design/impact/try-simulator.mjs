// Checks the working version: every result against the CSV, then keyboard, screen reader, links and motion.
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
const need = createRequire(new URL("../../web/package.json", import.meta.url));
const { chromium } = need("@playwright/test");
const url = new URL("simulator.html", import.meta.url).href;
const csv = readFileSync(new URL("../../results/analytics/fact_what_if.csv", import.meta.url), "utf8").trim().split("\n").slice(1).map((l) => {
  const [, month, quoted, plain, rest] = l.match(/^([^,]+),(?:"([^"]+)"|([^,]+)),(.*)$/);
  const v = rest.split(",");
  return { month, off: quoted ?? plain, correct: +v[6], reported: +v[8], missing: +v[10] };
});
const browser = await chromium.launch({ channel: "chrome" });
const money = (x) => "$" + x.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const open = async (q = "", o = {}) => {
  const page = await (await browser.newContext({ viewport: { width: 1366, height: 768 }, ...o })).newPage();
  page.on("pageerror", (e) => { throw e; });
  await page.goto(url + q);
  return page;
};
const tests = {
  "all 197 results match the CSV, from a shared link": async () => {
    const page = await open();
    for (const r of csv) {
      await page.goto(`${url}?month=${r.month}&off=${r.off}`);
      const [small, off, width] = await page.evaluate(() => [
        [...document.querySelectorAll("#nums dd")].map((d) => d.textContent),
        [...document.querySelectorAll(".rule[aria-checked=false]")].length,
        parseFloat(document.querySelector(".told").style.width),
      ]);
      assert(small[0].includes(money(r.reported)), `${r.month} ${r.off} ${small}`);
      assert(small[1].includes(money(r.missing)), `${r.month} ${r.off} ${small}`);
      assert(small[2].includes(money(r.correct)));
      assert.equal(off, r.off === "none" ? 0 : r.off.split(",").length);
      assert(Math.abs(width - (100 * r.reported) / r.correct) < 0.01);
    }
    assert.equal(csv.length, 197);
  },
  "keyboard: a switch turns off, the total is announced, the address keeps it": async () => {
    const page = await open();
    await page.focus("#m");
    for (let i = 0; i < 5; i++) await page.keyboard.press("Tab");
    await page.keyboard.press("Space");
    const s = page.getByRole("switch", { name: "Request source HV0005 (Lyft)" });
    assert.equal(await s.getAttribute("aria-checked"), "false");
    assert(await s.evaluate((e) => e === document.activeElement));
    assert.equal(await page.getByRole("status").textContent(), "Request source HV0005 (Lyft) off. Reported: $107.1 million. Left out: $17.2 million, 13.8%.");
    assert(page.url().endsWith("?month=2026-09&off=source_hv0005"));
    assert.equal(await page.locator(".off").count(), 1);
    await page.getByRole("button", { name: "All rules on" }).click();
    assert(page.url().endsWith("?month=2026-09"));
  },
  "a rule that hadn't started can't be switched off, and says why": async () => {
    const page = await open("?month=2025-02");
    const s = page.getByRole("switch", { name: "$2.00 airport fee" });
    assert.equal(await s.getAttribute("aria-disabled"), "true");
    assert(await page.locator("#d3").textContent() === "Can't be switched off: it started on 15 Mar 2026");
    await s.focus();
    await page.keyboard.press("Enter");
    assert.equal(await s.getAttribute("aria-checked"), "true");
    assert((await page.getByRole("status").textContent()).includes("hadn't started in February 2025"));
  },
  "changing the month turns a rule back on if it hadn't started": async () => {
    const page = await open("?month=2026-09&off=congestion_075,source_hv0005");
    await page.selectOption("#m", "2025-02");
    assert(page.url().endsWith("?month=2025-02&off=congestion_075"));
    assert((await page.getByRole("status").textContent()).includes("back on, because it hadn't started"));
  },
  "a bad link falls back safely": async () => {
    let page = await open("?month=2026-10&off=source_hv0005");
    assert((await page.locator("#why").textContent()).startsWith("October 2026 has no approved answer"));
    page = await open("?month=%3Cimg%20src=x%20onerror=alert(1)%3E&off=%3Cb%3E,airport_200");
    assert.equal(await page.inputValue("#m"), "2026-09");
    assert.equal(await page.locator("main img").count(), 0);
  },
  "movement is short, and off for reduced motion": async () => {
    const time = (p) => p.locator(".told").evaluate((e) => getComputedStyle(e).transitionDuration);
    assert.equal(await time(await open()), "0.25s");
    const still = await open("", { reducedMotion: "reduce" });
    assert(["0s", "none"].includes(await time(still)));
  },
  "phone: no sideways scroll, big enough targets, bar and all switches fit one screen": async () => {
    const page = await open("?month=2026-09&off=congestion_075,airport_200,source_hv0005", { viewport: { width: 360, height: 780 }, isMobile: true, hasTouch: true });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 360);
    for (const b of await page.locator(".rule, .act .b, #m").all()) assert((await b.boundingBox()).height >= 44);
    const plain = await open("", { viewport: { width: 360, height: 780 }, isMobile: true, hasTouch: true });
    const top = await plain.locator("#bar").boundingBox(), end = await plain.locator(".rule").last().boundingBox();
    assert(end.y + end.height - top.y < 700, "too tall");
    await plain.locator(".rule").last().tap();
    assert(plain.url().endsWith("off=source_hv0005"));
    const y = async () => (await plain.locator(".rule").first().boundingBox()).y;
    const before = await y();
    await plain.locator(".rule").nth(3).tap();
    assert(Math.abs((await y()) - before) < 1, "the switches moved");
  },
  "desktop: the first switch to try is on screen": async () => {
    const b = await (await open()).locator(".rule").last().boundingBox();
    assert(b.y + b.height <= 768, `ends at ${b.y + b.height}`);
  },
  "five off isn't called the 2022 query": async () => {
    const page = await open("?month=2026-09&off=surcharge_100,airport_175,congestion_075,airport_200,source_hv0005");
    assert((await page.locator("#both").textContent()).includes("It isn't the 2022 query"));
  },
  "axe finds no accessibility problems, light and dark": async () => {
    const source = readFileSync(need.resolve("axe-core/axe.min.js"), "utf8");
    for (const colorScheme of ["light", "dark"]) {
      const page = await open("?month=2025-02&off=congestion_075,airport_175", { colorScheme });
      await page.locator("summary").first().click();
      await page.evaluate(source);
      const found = await page.evaluate(() => window.axe.run().then((r) => r.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" ")}`)));
      assert.deepEqual(found, []);
    }
  },
};
await Promise.all(Object.entries(tests).map(async ([name, run]) => {
  try { await run(); console.log("ok   ", name); } catch (e) { process.exitCode = 1; console.log("FAIL ", name, "\n", e.message.slice(0, 500)); }
}));
await browser.close();
