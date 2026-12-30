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
  ".png": "image/png",
};
const INFRA = "../infra/2-app";
const HEADERS = {
  "Content-Security-Policy": readFileSync(join(INFRA, "content-policy.txt"), "utf8").trim(),
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
};
// The same script CloudFront runs before each request.
const address = new Function(`${readFileSync(join(INFRA, "address.js"), "utf8")}; return handler;`)();
const port = Number(process.env.PORT ?? 4173);

createServer((req, res) => {
  const asked = address({ request: { uri: req.url.split("?")[0] } });
  if (asked.statusCode) {
    res.writeHead(asked.statusCode, { ...HEADERS, Location: asked.headers.location.value });
    res.end();
    return;
  }
  const path = asked.uri;
  let file = normalize(join(ROOT, path));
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
