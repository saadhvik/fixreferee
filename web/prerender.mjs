// Writes every page as HTML. Stops if a results file is missing or has the wrong shape.
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { build } from "./.ssr/pages.js";

const read = (name) => JSON.parse(readFileSync(join("../results/web", name), "utf8"));
const manifest = JSON.parse(readFileSync("dist/.vite/manifest.json", "utf8"));
const safe = (s) => s.replaceAll("&", "&amp;").replaceAll('"', "&quot;").replaceAll("<", "&lt;");
const write = (path, body) => {
  const file = join("dist", path);
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(file, body);
};

const { pages, answers, site } = build(read);
const home = pages.find((p) => p.path === "/");
const style = manifest["src/style.css"].file;
for (const page of pages) {
  const entry = page.script && manifest[`src/entry/${page.script}.tsx`];
  const early = entry
    ? entry.imports.map((i) => `<link rel="modulepreload" href="/${manifest[i].file}">`).join("")
    : "";
  const title = page.path === "/" ? page.title : `${page.title} · FixReferee`;
  write(
    page.path.endsWith("/") ? `${page.path}index.html` : page.path,
    `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${safe(title)}</title>
<meta name="description" content="${safe(page.about)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="FixReferee">
<meta property="og:title" content="${safe(title)}">
<meta property="og:description" content="${safe(page.about)}">
<meta property="og:url" content="${site}${page.path}">
<meta property="og:image" content="${site}/preview.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="${safe(`FixReferee. ${home.about}`)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="${safe(title)}">
<meta name="twitter:description" content="${safe(page.about)}">
<meta name="twitter:image" content="${site}/preview.png">
<link rel="icon" href="/icon.svg">
<link rel="stylesheet" href="/${style}">
${early}${entry ? `<script type="module" src="/${entry.file}"></script>` : ""}
</head>
<body><div id="root"${page.props ? ` data-props="${safe(page.props)}"` : ""}>${page.html}</div></body>
</html>
`,
  );
}
for (const answer of answers) write(`answers/${answer.id}.json`, JSON.stringify(answer));
rmSync("dist/.vite", { recursive: true });
console.log(`${pages.length} pages written`);
