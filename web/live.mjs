// Checks the live site: every page, its headers, its console, wrong addresses, and all five rounds.
// SITE=https://… node live.mjs. Run after a release. Writes ../results/web/live.json.
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { chromium } from "@playwright/test";

const SITE = process.env.SITE;
const read = (name) => JSON.parse(readFileSync(`../results/web/${name}`, "utf8"));
const policy = readFileSync("../infra/2-app/content-policy.txt", "utf8").trim();
const sha = (x) => createHash("sha256").update(x).digest("hex");
const files = readdirSync("dist", { recursive: true, withFileTypes: true })
  .filter((f) => f.isFile())
  .map((f) => `${f.parentPath}/${f.name}`.replaceAll("\\", "/").replace(/^dist\//, ""));
const wrong = [];
const must = (ok, what) => ok || wrong.push(what);
const HEADERS = {
  "content-security-policy": policy,
  "x-content-type-options": "nosniff",
  "referrer-policy": "no-referrer",
  "strict-transport-security": "max-age=31536000",
};

// Every file is the one that was built, with the right headers.
for (const file of files) {
  const path = `/${file.replace(/index\.html$/, "")}`;
  const got = await fetch(SITE + path);
  must(got.status === 200, `${path} ${got.status}`);
  must(sha(Buffer.from(await got.arrayBuffer())) === sha(readFileSync(`dist/${file}`)), `${path} differs`);
  for (const [name, value] of Object.entries(HEADERS)) must(got.headers.get(name) === value, `${path} ${name}`);
}
const pages = files.filter((f) => f.endsWith("index.html")).map((f) => `/${f.replace(/index\.html$/, "")}`);
// Without the last slash, every page sends the visitor to the right address.
for (const path of pages.filter((p) => p !== "/")) {
  const got = await fetch(SITE + path.slice(0, -1), { redirect: "manual" });
  must(got.status === 301 && got.headers.get("location") === path, `${path} without its slash: ${got.status}`);
}
const missing = ["/nothing", "/nothing/", "/fixes/nothing/", "/explore/", "/monitor/data/", "/.git/config", "//example.com"];
for (const path of missing) {
  const got = await fetch(SITE + path);
  must(got.status === 404 && (await got.text()).includes("nothing at this address"), `${path} ${got.status}`);
  must(got.headers.get("content-security-policy") === policy, `${path} policy`);
}
const plain = await fetch(SITE.replace("https:", "http:"), { redirect: "manual" });
must(plain.status === 301 && plain.headers.get("location").startsWith("https:"), "http is not sent to https");

// Every page in a real browser, at both sizes: no console message, nothing off the side.
const sizes = {
  desktop: { viewport: { width: 1366, height: 768 } },
  phone: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 },
};
const rounds = read("answers.json");
const browser = await chromium.launch({ channel: "chrome" });
let looked = 0;
for (const [size, options] of Object.entries(sizes)) {
  const page = await (await browser.newContext({ ...options, baseURL: SITE })).newPage();
  let at = "";
  page.on("console", (m) => wrong.push(`${size} ${at} console: ${m.text()}`));
  page.on("pageerror", (e) => wrong.push(`${size} ${at} error: ${e.message}`));
  page.on("request", (r) => must(r.url().startsWith(SITE), `${size} ${at} asked for ${r.url()}`));
  for (const path of pages) {
    at = path;
    const got = await page.goto(path, { waitUntil: "load" });
    must(got.status() === 200, `${size} ${path} ${got.status()}`);
    const off = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    must(off <= 0, `${size} ${path} runs off the side`);
    looked += 1;
  }
  for (const round of rounds) {
    at = `round ${round.id}`;
    await page.goto(round.id === 1 ? "/play/" : `/play/${round.id}/`);
    await page.getByRole("button", { name: round.label === "good" ? "Approve" : "Reject" }).click();
    must(await page.getByText("You were right.").waitFor().then(() => true, () => false), `${size} ${at} answer`);
    must((await page.getByRole("heading", { level: 1 }).textContent()) === round.headline.text, `${size} ${at} headline`);
  }
  await page.getByRole("link", { name: "See your score" }).click();
  must(await page.getByText(`You got ${rounds.length} of ${rounds.length}`).first().waitFor().then(() => true, () => false), `${size} score`);
}
await browser.close();
const out = {
  site: SITE,
  checked: new Date().toISOString(),
  files: files.length,
  pages: pages.length,
  page_views: looked,
  rounds_played: rounds.length * Object.keys(sizes).length,
  wrong_addresses: missing.length,
  problems: wrong,
};
writeFileSync("../results/web/live.json", `${JSON.stringify(out, null, 1)}\n`);
console.log(JSON.stringify(out, null, 1));
process.exit(wrong.length ? 1 : 0);
