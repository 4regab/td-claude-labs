/* Downloads the browser runtime into shared/vendor/ so the labs never call a CDN or PyPI.
 *
 *   node tools/vendor.mjs            download what is missing, check every sha256, rebuild the lock and the license folder
 *   node tools/vendor.mjs --force    download everything again
 *
 * Input:  tools/vendor-manifest.json   exact URLs and sha256 of every file (made by tools/resolve-manifest.mjs)
 * Output: shared/vendor/pyodide/       pyodide.js/.mjs/.asm.js/.asm.wasm, python_stdlib.zip, a trimmed pyodide-lock.json and the wheels
 *         shared/vendor/LICENSES/      license files of Pyodide and of every wheel
 *         shared/vendor/SHA256SUMS.txt sha256 of every vendored file (the trimmed lock included)
 *         sw.js                        VENDOR_ID line is rewritten from those checksums
 * Needs Node 18 or newer. No npm packages.
 */
import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";
import { updateVendorId } from "./vendor-id.mjs";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const manifest = JSON.parse(fs.readFileSync(path.join(root, "tools", "vendor-manifest.json"), "utf8"));
const VENDOR = path.join(root, "shared", "vendor");
const DIR = path.join(VENDOR, "pyodide");
const LIC = path.join(VENDOR, "LICENSES");
const force = process.argv.includes("--force");
const sha = b => crypto.createHash("sha256").update(b).digest("hex");
fs.mkdirSync(DIR, { recursive: true });
fs.mkdirSync(LIC, { recursive: true });

async function get(url, tries = 4) {
  for (let i = 0; ; i++) {
    try {
      const r = await fetch(url);
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return Buffer.from(await r.arrayBuffer());
    } catch (e) { if (i >= tries - 1) throw new Error(`${url}: ${e.message}`); await new Promise(r => setTimeout(r, 1000 * (i + 1))); }
  }
}
async function fetchChecked(name, url, want) {
  const file = path.join(DIR, name);
  if (!force && fs.existsSync(file) && sha(fs.readFileSync(file)) === want) return fs.readFileSync(file);
  const b = await get(url);
  if (sha(b) !== want) throw new Error(`sha256 mismatch for ${name}: got ${sha(b)}, expected ${want}`);
  fs.writeFileSync(file, b);
  console.log("downloaded", name, b.length);
  return b;
}

/* tiny zip reader: list entries and read one (enough for license files in wheels) */
function zipEntries(buf) {
  let e = buf.length - 22;
  while (e >= 0 && buf.readUInt32LE(e) !== 0x06054b50) e--;
  const n = buf.readUInt16LE(e + 10);
  let p = buf.readUInt32LE(e + 16);
  const out = [];
  for (let i = 0; i < n; i++) {
    const method = buf.readUInt16LE(p + 10), csize = buf.readUInt32LE(p + 20);
    const nl = buf.readUInt16LE(p + 28), xl = buf.readUInt16LE(p + 30), cl = buf.readUInt16LE(p + 32), off = buf.readUInt32LE(p + 42);
    const name = buf.toString("utf8", p + 46, p + 46 + nl);
    out.push({ name, read() {
      const lo = off + 30 + buf.readUInt16LE(off + 26) + buf.readUInt16LE(off + 28), data = buf.subarray(lo, lo + csize);
      return method === 0 ? data : zlib.inflateRawSync(data);
    } });
    p += 46 + nl + xl + cl;
  }
  return out;
}

/* 1. runtime */
const keep = new Set();
for (const [name, r] of Object.entries(manifest.runtime)) {
  keep.add(name);
  if (name !== "pyodide-lock.json") await fetchChecked(name, r.url, r.sha256);
}

/* Some static servers (python -m http.server on Windows) send .mjs as text/plain, which browsers refuse for modules.
   A byte-identical copy named .js is served as JavaScript everywhere, and py-core.js imports that one. */
fs.copyFileSync(path.join(DIR, "pyodide.mjs"), path.join(DIR, "pyodide.module.js"));
keep.add("pyodide.module.js");

/* 2. wheels (a few at a time) */
const pkgs = Object.entries(manifest.packages);
for (let i = 0; i < pkgs.length; i += 6) {
  await Promise.all(pkgs.slice(i, i + 6).map(([, p]) => { keep.add(p.entry.file_name); return fetchChecked(p.entry.file_name, p.url, p.entry.sha256); }));
}

/* 3. trimmed lock: only the vendored packages */
const lock = { info: manifest.lockInfo, packages: Object.fromEntries(pkgs.map(([n, p]) => [n, p.entry])) };
fs.writeFileSync(path.join(DIR, "pyodide-lock.json"), JSON.stringify(lock));

/* 4. licenses */
const licRe = /\.dist-info\/(?:licenses\/)?(?:[^/]*\/)*(LICEN[CS]E|COPYING|NOTICE|AUTHORS)[^/]*$/i;
for (const f of fs.readdirSync(LIC)) fs.rmSync(path.join(LIC, f), { recursive: true, force: true });
const rows = [];
/* wheels that ship no license file: the license is the one of the upstream project */
const NOTES = {
  "fastmcp-slim": "Apache-2.0, same project and license text as fastmcp (see fastmcp-*/)",
  "jiter": "MIT (https://github.com/pydantic/jiter/blob/main/LICENSE)",
  "libopenssl": "OpenSSL 1.1.1w, OpenSSL License plus SSLeay License (https://www.openssl.org/source/license-openssl-ssleay.txt)",
  "ssl": "CPython ssl module repackaged by Pyodide, PSF License (https://docs.python.org/3/license.html)",
};
for (const [n, p] of pkgs) {
  const wheel = fs.readFileSync(path.join(DIR, p.entry.file_name));
  const dir = path.join(LIC, `${p.entry.name}-${p.entry.version}`);
  let found = 0, spdx = "";
  for (const z of zipEntries(wheel)) {
    if (/\.dist-info\/METADATA$/.test(z.name)) {
      const m = z.read().toString("utf8");
      spdx = (/^License-Expression: (.+)$/m.exec(m) || /^License: (.{1,60})$/m.exec(m) || /^Classifier: License :: (?:OSI Approved :: )?(.+)$/m.exec(m) || [])[1] || "";
    }
    if (licRe.test(z.name) && !z.name.endsWith("/")) {
      fs.mkdirSync(dir, { recursive: true });
      fs.writeFileSync(path.join(dir, path.basename(z.name)), z.read());
      found++;
    }
  }
  rows.push(`${p.entry.name} ${p.entry.version} | ${spdx.trim() || "see wheel metadata"} | ${found ? "license file(s) in " + path.basename(dir) + "/" : NOTES[n] || "no license file inside the wheel (see the project page)"}`);
}
const pyodideLicense = (await get(`https://raw.githubusercontent.com/pyodide/pyodide/${manifest.pyodide}/LICENSE`)).toString("utf8");
fs.writeFileSync(path.join(LIC, `Pyodide-${manifest.pyodide}-LICENSE-MPL-2.0.txt`), pyodideLicense);
fs.writeFileSync(path.join(LIC, "README.md"), `# Licenses of vendored code

Pyodide ${manifest.pyodide} (pyodide.js, pyodide.mjs, pyodide.asm.js, pyodide.asm.wasm, python_stdlib.zip) is under the Mozilla Public License 2.0.
The license text is in this folder. The Python standard library zip and CPython are under the PSF License (https://docs.python.org/3/license.html).
The WebAssembly build also contains Emscripten runtime code (MIT / University of Illinois NCSA).

Python packages (name version | license in the wheel metadata | where the file is):

${rows.map(r => "- " + r).join("\n")}

Rebuilt by tools/vendor.mjs.
`);

/* 5. remove files that are no longer in the manifest, then write checksums */
for (const f of fs.readdirSync(DIR)) if (!keep.has(f) && f !== "pyodide-lock.json") { fs.rmSync(path.join(DIR, f)); console.log("removed", f); }
const sums = fs.readdirSync(DIR).sort().map(f => `${sha(fs.readFileSync(path.join(DIR, f)))}  pyodide/${f}`);
fs.writeFileSync(path.join(VENDOR, "SHA256SUMS.txt"), sums.join("\n") + "\n");
/* the service worker names its vendor cache after the checksums (this folder and shared/vendor/codemirror), so a re-vendor always starts a fresh cache */
const vendorId = updateVendorId(root);
const total = fs.readdirSync(DIR).reduce((s, f) => s + fs.statSync(path.join(DIR, f)).size, 0);
const biggest = fs.readdirSync(DIR).map(f => [f, fs.statSync(path.join(DIR, f)).size]).sort((a, b) => b[1] - a[1])[0];
console.log(`VENDOR_ID ${vendorId}; vendored ${fs.readdirSync(DIR).length} files, ${(total / 1048576).toFixed(1)} MB; biggest ${biggest[0]} ${(biggest[1] / 1048576).toFixed(1)} MB (GitHub limit 100 MB)`);




