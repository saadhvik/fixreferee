import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test as base, type Page } from "@playwright/test";
import { DATA_PAGE } from "../src/parts";

const results = (name: string) => JSON.parse(readFileSync(`../results/web/${name}`, "utf8"));
const rounds = results("rounds.json");
const answers = results("answers.json");
const explore = results("explore.json");
const home = results("home.json");
const monitor = results("monitor.json");

// Any script error or blocked asset fails the test, unless a test expects it.
const test = base.extend<{ problems: string[] }>({
  problems: [
    async ({ page }, use) => {
      const problems: string[] = [];
      page.on("console", (m) => m.type() === "error" && problems.push(m.text()));
      page.on("pageerror", (e) => problems.push(e.message));
      await use(problems);
      expect(problems).toEqual([]);
    },
    { auto: true },
  ],
});

const address = (id: number) => (id === 1 ? "/play/" : `/play/${id}/`);
const noSideways = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

test("a visitor can play a round from the home page without scrolling", async ({ page, isMobile }) => {
  await page.goto("/");
  await expect(page.getByText(home.score.text)).toBeVisible();
  await expect(page.getByRole("link", { name: "Saadhvik Muddana" })).toHaveAttribute(
    "href",
    "https://github.com/saadhvik",
  );
  if (!isMobile) await expect(page.getByRole("button", { name: "Reject" })).toBeInViewport({ ratio: 1 });
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(answers[0].headline.text);
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
  // Focus lands on the headline, so a screen reader must hear the outcome there too.
  await expect(page.getByRole("heading", { level: 1 })).toHaveAccessibleDescription(/You were right\. BAD FIX/);
  await expect(page.getByText("You were right.")).toBeVisible();
  await expect(page.getByText("Show the answer without playing")).toHaveCount(0);
  await expect(
    page.getByText(`Row ${rounds[0].trip.row.toLocaleString("en-US")} of ${rounds[0].trip.file}`),
  ).toBeVisible();
});

test("all five rounds show what the results say, and add up to a score", async ({ page }) => {
  for (const [i, round] of rounds.entries()) {
    const answer = answers[i];
    await page.goto(address(round.id));
    await expect(page.getByText(round.changed.text)).toBeVisible();
    await expect(page.getByText(round.says.text)).toBeVisible();
    // The page itself must not hold the answer.
    const source = await (await page.request.get(address(round.id))).text();
    expect(source).not.toContain(answer.model);
    expect(source).not.toContain(answer.headline.text);
    await page.getByRole("button", { name: "Approve" }).click();
    for (const p of answer.proof) await expect(page.getByText(p.text)).toBeVisible();
    await expect(page.getByText(`Written by ${answer.model}.`)).toBeVisible();
    // Every figure in the KPI table, as the results have it.
    for (const row of answer.kpi.rows) {
      const line = page
        .locator(".kpi tbody tr")
        .filter({ has: page.getByRole("rowheader", { name: row.name, exact: true }) });
      await expect(line.getByRole("cell")).toHaveText([
        `${row.today.value}${row.today.gap ?? ""}`,
        `${row.fix.value}${row.fix.gap ?? ""}`,
        row.reference,
      ]);
    }
    if (answer.kpi.headline) await expect(page.getByText(answer.kpi.headline.text)).toBeVisible();
    if (answer.why) await expect(page.getByText(answer.why.text)).toBeVisible();
    for (const r of answer.reasons) {
      const line = page.getByRole("listitem").filter({ hasText: r.why });
      await expect(line).toContainText(r.trips.toLocaleString("en-US"));
    }
  }
  await page.getByRole("link", { name: "See your score" }).click();
  const good = answers.filter((a: { label: string }) => a.label === "good").length;
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(`You got ${good} of ${answers.length}`);
  await page.getByRole("link", { name: "Play again" }).click();
  await page.goto("/play/score/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("0 of 5 rounds played");
});

test("a round works with the keyboard alone", async ({ page, isMobile }) => {
  test.skip(isMobile);
  await page.goto("/play/2/");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to the page" })).toBeFocused();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Full reply" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Approve" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Round 3" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/play\/3\/$/);
});

test("a slow or failed answer says so and can be tried again", async ({ page, problems }) => {
  let broken = true;
  await page.route("**/answers/1.json", async (route) => {
    if (!broken) return route.continue();
    await new Promise((r) => setTimeout(r, 1500));
    await route.fulfill({ status: 500, body: "" });
  });
  await page.goto("/play/");
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Loading the answer…")).toBeVisible();
  await expect(page.getByText("The answer didn’t load.")).toBeVisible();
  broken = false;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("That’s not right.")).toBeVisible();
  expect(problems.splice(0).every((p) => p.includes("500"))).toBe(true);
});

test("offline is named, and an opened round still works", async ({ page, context, problems }) => {
  await page.goto("/play/", { waitUntil: "networkidle" });
  await context.setOffline(true);
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText("You were right.")).toBeVisible();
  await context.setOffline(false);
  await page.route("**/answers/2.json", (route) => route.abort());
  await page.goto("/play/2/", { waitUntil: "networkidle" });
  await context.setOffline(true);
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText("You’re offline.")).toBeVisible();
  problems.length = 0;
});

test("the game still works when the browser blocks storage", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "sessionStorage", {
      get: () => {
        throw new Error("blocked");
      },
    });
  });
  await page.goto("/play/");
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText("You were right.")).toBeVisible();
});

test("the fixes page filters, keeps them in the address, and can be cleared", async ({ page }) => {
  await page.goto("/fixes/");
  const all = explore.fixes.length;
  await expect(page.getByText(`Showing ${all} of ${all}`)).toBeVisible();
  await page.getByLabel("The fix is").selectOption("bad");
  await page.getByLabel("FixReferee said").selectOption("REJECT");
  const some = explore.fixes.filter(
    (f: { label: string; verdict: string }) => f.label === "bad" && f.verdict === "REJECT",
  ).length;
  await expect(page.getByText(`Showing ${some} of ${all}`)).toBeVisible();
  await page.reload();
  await expect(page.getByText(`Showing ${some} of ${all}`)).toBeVisible();
  await page.goto("/fixes/?label=unknown&verdict=REJECT");
  await expect(page.getByText("No fix matches these filters.")).toBeVisible();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page.getByText(`Showing ${all} of ${all}`)).toBeVisible();
});

test("every fix has its own page, without any script", async ({ page, isMobile }) => {
  test.skip(isMobile);
  for (const f of explore.fixes) {
    const page_ = await page.request.get(`/fixes/${f.slug}/`);
    expect(page_.status(), f.slug).toBe(200);
    expect(await page_.text()).not.toContain("<script");
  }
  expect((await page.request.get("/fixes/nothing/")).status()).toBe(404);
});

test("a fix page shows the numbers from the results", async ({ page }) => {
  for (const slug of ["c06-gpt-6-2-sol", "c10-qwen4-max"]) {
    const fix = results("fixes.json").find((f: { slug: string }) => f.slug === slug);
    await page.goto(`/fixes/${slug}/`);
    await expect(page.locator(".kpi tbody tr")).toHaveCount(fix.kpi.rows.length);
    for (const note of fix.kpi.notes) await expect(page.getByText(note.text)).toBeVisible();
  }
});

test("monitor shows every month as the results have it", async ({ page }) => {
  await page.clock.setFixedTime(new Date(Date.parse(monitor.next.at) - 60_000));
  await page.goto("/monitor/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(monitor.title.text);
  for (const w of [monitor.meaning, ...monitor.why, ...monitor.notes, monitor.tested])
    await expect(page.getByText(w.text)).toBeVisible();
  await expect(page.locator(".months tbody tr")).toHaveCount(monitor.months.length);
  for (const m of monitor.months) {
    const line = page.locator(".months tbody tr").filter({ hasText: m.month });
    await expect(line.locator("td")).toHaveText([
      m.aws ? "AWS" : "My computer",
      m.verdict.replace("_", " "),
      m.flagged === null ? "none" : m.flagged.toLocaleString("en-US"),
      m.trips,
      m.valid,
      m.invalid,
      m.charges,
    ]);
  }
  await expect(page.getByRole("heading", { name: monitor.next.title.text })).toBeVisible();
  await expect(page.getByText("Example, not a record")).toHaveCount(monitor.examples.length);
  for (const x of monitor.examples) await expect(page.getByText(x.body.text)).toBeVisible();
});

test("the data page shows every trip as the results have it", async ({ page }) => {
  test.skip(!DATA_PAGE, "not released");
  const view = results("data.json");
  await page.goto("/monitor/");
  await page.getByRole("link", { name: "Data", exact: true }).click();
  await expect(page).toHaveURL(/\/monitor\/data\/$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(view.title.text);
  for (const w of [view.intro, view.money, view.all, view.number, view.real, view.tested, view.fails])
    await expect(page.getByText(w.text)).toBeVisible();
  for (const s of view.steps) {
    const cells = [s.in, s.out, s.aside].map((n: number) => n.toLocaleString("en-US"));
    await expect(page.locator(".steps tbody tr").filter({ hasText: s.name }).locator("td")).toHaveText([
      ...cells,
      s.charges,
    ]);
  }
  await expect(page.locator(".aside tbody tr")).toHaveCount(view.aside.length);
  await expect(page.locator(".broke tbody tr")).toHaveCount(view.tests.length);
});

test("monitor doesn't promise a check that is already due", async ({ page }) => {
  await page.clock.setFixedTime(new Date(Date.parse(monitor.next.at) + 60_000));
  await page.goto("/monitor/");
  await expect(page.getByRole("heading", { name: monitor.next.passed.text })).toBeVisible();
  await expect(page.getByText(monitor.next.passedBody.text)).toBeVisible();
  await expect(page.getByText(monitor.next.title.text)).toHaveCount(0);
});

test("every link on the site leads somewhere", async ({ page, isMobile }) => {
  test.skip(isMobile);
  const seen = new Set<string>();
  const waiting = ["/", "/play/score/"];
  while (waiting.length) {
    const path = waiting.pop()!;
    if (seen.has(path)) continue;
    seen.add(path);
    const response = await page.request.get(path);
    expect(response.status(), path).toBe(200);
    for (const [, to] of (await response.text()).matchAll(/href="(\/[^"#?]*)"/g))
      if (to && !to.includes(".")) waiting.push(to);
  }
  expect(seen.size).toBeGreaterThan(60);
});

test("addresses work with or without the last slash, and a wrong one says so", async ({ page, request, problems }) => {
  const get = (path: string) => request.get(path, { maxRedirects: 0 });
  for (const path of ["/play", "/play/score", "/fixes", "/fixes/c05-claude-opus-5-6", "/monitor"]) {
    const got = await get(path);
    expect([got.status(), got.headers().location], path).toEqual([301, `${path}/`]);
  }
  // None of these may send a visitor to another site.
  for (const path of ["/nothing/", "/fixes/nothing/", "/index.txt", "/.git/config", "/%2F%2Fexample.com"])
    expect((await get(path)).status(), path).toBe(404);
  if (!DATA_PAGE) expect((await get("/monitor/data/")).status()).toBe(404);
  const response = await page.goto("/nothing/");
  const headers = response?.headers() ?? {};
  expect(headers["content-security-policy"]).toBe(
    readFileSync("../infra/2-app/content-policy.txt", "utf8").trim(),
  );
  await expect(page.getByRole("link", { name: "Play" }).first()).toBeVisible();
  expect(problems.splice(0).every((p) => p.includes("404"))).toBe(true);
});

test("every page has its own link preview, and the picture loads", async ({ page, isMobile }) => {
  test.skip(isMobile);
  const site = results("common.json").site;
  const plain = (s: string) => s.replaceAll("&quot;", '"').replaceAll("&lt;", "<").replaceAll("&amp;", "&");
  const paths = ["/", "/play/", "/play/score/", "/fixes/", "/monitor/", "/404.html"];
  paths.push(...[2, 3, 4, 5].map((n) => `/play/${n}/`), ...[1, 2, 3, 4, 5].map((n) => `/play/reply-${n}/`));
  paths.push(...explore.fixes.map((f: { slug: string }) => `/fixes/${f.slug}/`));
  const seen = new Set<string>();
  for (const path of paths) {
    const html = await (await page.request.get(path)).text();
    const tag = (name: string) =>
      plain(html.match(new RegExp(`<meta (?:name|property)="${name}" content="([^"]*)">`))?.[1] ?? "");
    const title = plain(html.match(/<title>([^<]*)</)?.[1] ?? "");
    const about = tag("description");
    expect(title.length, path).toBeGreaterThan(5);
    expect([tag("og:title"), tag("twitter:title")], path).toEqual([title, title]);
    expect(about.length, path).toBeGreaterThan(20);
    expect([tag("og:description"), tag("twitter:description")], path).toEqual([about, about]);
    expect(tag("og:url"), path).toBe(`${site}${path}`);
    expect([tag("og:image"), tag("twitter:image")], path).toEqual([`${site}/preview.png`, `${site}/preview.png`]);
    expect(tag("twitter:card"), path).toBe("summary_large_image");
    expect(tag("og:image:alt"), path).toBe(`FixReferee. ${home.score.text}`);
    seen.add(`${title} ${about}`);
  }
  expect(seen.size).toBe(paths.length);
  expect(paths.length).toBe(72);
  const picture = await page.request.get("/preview.png");
  expect([picture.status(), picture.headers()["content-type"]]).toEqual([200, "image/png"]);
  // Width and height are stored at fixed places in a PNG.
  const bytes = await picture.body();
  expect([bytes.readUInt32BE(16), bytes.readUInt32BE(20)]).toEqual([1200, 630]);
});

test("a fix page's preview says what the results say", async ({ page, isMobile }) => {
  test.skip(isMobile);
  const said = { APPROVE: "approved it", REJECT: "rejected it", NEEDS_HUMAN: "sent it to a person" };
  for (const f of results("fixes.json")) {
    const html = await (await page.request.get(`/fixes/${f.slug}/`)).text();
    const about = html.match(/<meta name="description" content="([^"]*)">/)?.[1] ?? "";
    const right = f.label === "unknown" ? "couldn’t settle" : `a ${f.label} fix`;
    expect(about, f.slug).toContain(f.model);
    expect(about, f.slug).toContain(right);
    expect(about.includes("can be challenged"), f.slug).toBe(f.challenge !== null);
    const both = `both ${said[f.verdict as keyof typeof said]}`;
    if (f.verdict === f.dbt) expect(about, f.slug).toContain(both);
    else {
      expect(about, f.slug).toContain(`FixReferee ${said[f.verdict as keyof typeof said]}`);
      expect(about, f.slug).toContain(`dbt tests ${said[f.dbt as keyof typeof said]}`);
    }
  }
});

test("the browser refuses scripts that aren't ours", async ({ page, problems }) => {
  await page.goto("/");
  await page.evaluate(() => {
    const typed = document.createElement("script");
    typed.textContent = "window.ran = true";
    const elsewhere = document.createElement("script");
    elsewhere.src = "https://example.com/x.js";
    document.head.append(typed, elsewhere);
  });
  await expect.poll(() => problems.length).toBeGreaterThanOrEqual(2);
  expect(await page.evaluate(() => "ran" in window)).toBe(false);
  expect(problems.splice(0).every((p) => p.includes("Content Security Policy"))).toBe(true);
});

const PAGES = [
  "/",
  "/play/3/",
  "/play/reply-5/",
  "/play/score/",
  "/fixes/",
  "/monitor/",
  ...(DATA_PAGE ? ["/monitor/data/"] : []),
  "/fixes/c01-gpt-6-2-sol/",
  "/fixes/c12-claude-opus-5-6/",
  "/nothing",
];
for (const scheme of ["light", "dark"] as const) {
  test(`no accessibility errors in ${scheme}, and nothing runs off the side`, async ({ page, problems }) => {
    test.setTimeout(60_000);
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
    const check = async (name: string) => {
      const found = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
        .analyze();
      expect(found.violations.map((v) => `${name}: ${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
      expect(await noSideways(page), name).toBeLessThanOrEqual(0);
    };
    for (const path of PAGES) {
      await page.goto(path);
      await check(path);
    }
    for (const id of [1, 5]) {
      await page.goto(address(id));
      await page.getByRole("button", { name: "Approve" }).click();
      await page.getByText("Written by").waitFor();
      await check(`answer ${id}`);
    }
    problems.splice(0, problems.length, ...problems.filter((p) => !p.includes("404")));
  });
}

test("the page fits at 200% zoom, and with larger text", async ({ page, isMobile }) => {
  test.skip(isMobile);
  await page.setViewportSize({ width: 683, height: 384 });
  for (const path of PAGES.slice(0, 7)) {
    await page.goto(path);
    expect(await noSideways(page), path).toBeLessThanOrEqual(0);
    await page.evaluate(() => (document.documentElement.style.fontSize = "200%"));
    expect(await noSideways(page), `${path} with large text`).toBeLessThanOrEqual(0);
  }
});

test("the receipt prints its last line only when motion is welcome", async ({ page }) => {
  for (const [motion, name] of [
    ["no-preference", "print"],
    ["reduce", "none"],
  ] as const) {
    await page.emulateMedia({ reducedMotion: motion });
    await page.goto("/play/");
    await page.getByRole("button", { name: "Approve" }).click();
    await expect(page.locator(".print")).toHaveCSS("animation-name", name);
  }
});
