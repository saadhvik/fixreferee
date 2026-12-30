// Builds the whole site as one page with a script, a stylesheet and two fonts, in preview/out.
import { execFileSync } from "node:child_process";
import { copyFileSync, cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { build } from "esbuild";

const root = resolve(import.meta.dirname, ".."), out = join(root, "preview/out");
rmSync(out, { recursive: true, force: true }); mkdirSync(out, { recursive: true });
const common = {
  bundle: true, jsx: "automatic", tsconfig: join(root, "tsconfig.json"), logLevel: "error",
  alias: { "next/link": join(root, "preview/shims/link.tsx"), "next/navigation": join(root, "preview/shims/navigation.ts") },
  define: { "process.env.NODE_ENV": '"production"', "process.env.NEXT_PUBLIC_PREVIEW": '"1"' },
};
await build({ ...common, entryPoints: [join(root, "preview/client.tsx")], outfile: join(out, "app.js"), minify: true, format: "iife", target: "es2022" });
const server = join(root, "node_modules/.cache/preview-server.cjs");
await build({ ...common, entryPoints: [join(root, "preview/server.tsx")], outfile: server, platform: "node", format: "cjs" });
const { html } = (await import(pathToFileURL(server).href)).default;

const css = join(root, "node_modules/.cache/preview.css");
execFileSync(process.execPath, [join(root, "node_modules/@tailwindcss/cli/dist/index.mjs"), "-i", join(root, "app/globals.css"), "-o", css, "--minify"], { cwd: root, stdio: "pipe" });
const fonts = `@font-face{font-family:Geist;src:url(geist.woff2) format("woff2");font-weight:100 900;font-display:swap}@font-face{font-family:"Geist Mono";src:url(geist-mono.woff2) format("woff2");font-weight:100 900;font-display:swap}:root{--font-geist-sans:Geist;--font-geist-mono:"Geist Mono"}`;
writeFileSync(join(out, "app.css"), fonts + readFileSync(css, "utf8"));
cpSync(join(root, "public/report"), join(out, "report"), { recursive: true });
copyFileSync(join(root, "node_modules/geist/dist/fonts/geist-sans/Geist-Variable.woff2"), join(out, "geist.woff2"));
copyFileSync(join(root, "node_modules/geist/dist/fonts/geist-mono/GeistMono-Variable.woff2"), join(out, "geist-mono.woff2"));
writeFileSync(join(out, "index.html"), `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>FixReferee website</title>
<meta name="claude:search" content="An interactive website about checking AI-written fixes to data pipelines, told with real New York yellow taxi trips. Switching off a fee makes dots, each worth 1,000 trips, fall out of a monthly report. It has a scrolling receipt scene, a sorter for 40 AI fixes, a draggable time chart, pages from a Power BI report and a Lab for 20 months. Sky blue and white, large type, spring motion. Also called a data story, portfolio site or what-if simulator.">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="app.css">
</head>
<body>
<div id="root">${html}</div>
<script src="app.js" defer></script>
</body>
</html>
`);
console.log("Built preview/out");
