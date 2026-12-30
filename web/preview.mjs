// Draws the picture that link previews show. Part of the build, so its words always match the results.
import { readFileSync } from "node:fs";
import { chromium } from "@playwright/test";

const { text } = JSON.parse(readFileSync("../results/web/home.json", "utf8")).score;
const [first, ...rest] = text.split(/(?<=\.) /);
if (!rest.length || /[<&]/.test(text)) throw new Error("The score has changed shape. Check the picture.");
const css = readFileSync("src/style.css", "utf8");
const token = (name) => css.match(new RegExp(`--${name}: (#\\w+)`))[1];

const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
await page.setContent(`<!doctype html><style>
* { box-sizing: border-box; margin: 0 }
body { width: 1200px; height: 630px; background: ${token("bg")}; color: ${token("ink")};
  font-family: system-ui, "Segoe UI", sans-serif; font-variant-numeric: tabular-nums }
header { height: 150px; padding: 0 72px; background: ${token("cab")}; font-size: 76px; font-weight: 700; line-height: 146px }
main { height: 480px; padding: 0 72px; display: flex; flex-direction: column; justify-content: center; gap: 34px }
h1 { font-size: 88px; line-height: 1.08; letter-spacing: -0.02em; text-wrap: balance }
p { font-size: 52px; line-height: 1.2; text-wrap: balance }
</style><header>FixReferee</header><main><h1>${first}</h1><p>${rest.join(" ")}</p></main>`);
await page.screenshot({ path: "dist/preview.png" });
await browser.close();
