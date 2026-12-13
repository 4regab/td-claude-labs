/* Static server for the runtime tests. Counts every byte it sends.
 *   node tools/test/serve.mjs [port=8140] [--gzip] [--root <folder>]
 * --gzip  compress text, JavaScript, JSON, WebAssembly and zip-less types the way GitHub Pages does, so the
 *         "bytes" numbers match what a visitor downloads. Wheels and python_stdlib.zip are already compressed and are sent as they are.
 * GET /__stats        {requests, bytes, files:{path:bytes}}
 * GET /__stats/reset  zero the counters
 */
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";

const rootArg = process.argv.indexOf("--root");   // --root <folder> serves another folder (the update test uses a copy of the site)
const root = rootArg > 0 ? path.resolve(process.argv[rootArg + 1]) : path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const port = +(process.argv.find(a => /^\d+$/.test(a)) || 8140);
const gzipOn = process.argv.includes("--gzip");
const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json", ".css": "text/css",
  ".wasm": "application/wasm", ".py": "text/x-python; charset=utf-8", ".md": "text/markdown", ".txt": "text/plain", ".png": "image/png", ".jpg": "image/jpeg",
  ".webp": "image/webp", ".svg": "image/svg+xml", ".zip": "application/zip", ".whl": "application/octet-stream" };
const COMPRESS = new Set([".html", ".js", ".mjs", ".json", ".css", ".wasm", ".py", ".md", ".txt", ".svg"]);
let stats = { requests: 0, bytes: 0, files: {} };

http.createServer((req, res) => {
  const url = new URL(req.url, "http://x");
  if (url.pathname === "/__stats") { res.setHeader("content-type", "application/json"); return res.end(JSON.stringify(stats)); }
  if (url.pathname === "/__stats/reset") { stats = { requests: 0, bytes: 0, files: {} }; return res.end("ok"); }
  let p = path.join(root, decodeURIComponent(url.pathname));
  if (!p.startsWith(root)) { res.statusCode = 403; return res.end(); }
  if (fs.existsSync(p) && fs.statSync(p).isDirectory()) p = path.join(p, "index.html");
  if (!fs.existsSync(p)) { res.statusCode = 404; return res.end("not found"); }
  const ext = path.extname(p).toLowerCase();
  let body = fs.readFileSync(p);
  const etag = '"' + crypto.createHash("md5").update(body).digest("hex") + '"';
  res.setHeader("etag", etag);
  res.setHeader("cache-control", "max-age=600");       // what GitHub Pages sends
  res.setHeader("content-type", TYPES[ext] || "application/octet-stream");
  if (req.headers["if-none-match"] === etag) { res.statusCode = 304; return res.end(); }
  if (gzipOn && COMPRESS.has(ext) && /gzip/.test(req.headers["accept-encoding"] || "")) { body = zlib.gzipSync(body, { level: 6 }); res.setHeader("content-encoding", "gzip"); }
  res.setHeader("content-length", body.length);
  stats.requests++; stats.bytes += body.length; stats.files[url.pathname] = (stats.files[url.pathname] || 0) + body.length;
  res.end(body);
}).listen(port, () => console.log(`serving ${root} on http://localhost:${port}${gzipOn ? " (gzip)" : ""}`));

