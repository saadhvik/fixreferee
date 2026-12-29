// Serves dist/ on this computer the way CloudFront will: compressed, cached, and with the same
// security headers. For testing only.
import { createServer } from "node:http";
import { existsSync, readFileSync, statSync } from "node:fs";
import { extname, join, normalize, resolve, sep } from "node:path";
import { brotliCompressSync } from "node:zlib";

const ROOT = resolve("dist");
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript",
  ".css": "text/css",
  ".json": "application/json",
  ".svg": "image/svg+xml",
};
const HEADERS = {
  "Content-Security-Policy":
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
};
const port = Number(process.env.PORT ?? 4173);

createServer((req, res) => {
  const path = decodeURIComponent(new URL(req.url, "http://x").pathname);
  let file = normalize(join(ROOT, path.endsWith("/") ? `${path}index.html` : path));
  const found = file.startsWith(ROOT + sep) && existsSync(file) && statSync(file).isFile();
  if (!found) file = join(ROOT, "404.html");
  res.writeHead(found ? 200 : 404, {
    ...HEADERS,
    "Content-Type": TYPES[extname(file)] ?? "application/octet-stream",
    "Content-Encoding": "br",
    "Cache-Control": path.startsWith("/assets/") ? "public, max-age=31536000, immutable" : "no-cache",
  });
  res.end(brotliCompressSync(readFileSync(file)));
}).listen(port, "127.0.0.1", () => console.log(`http://127.0.0.1:${port}`));
