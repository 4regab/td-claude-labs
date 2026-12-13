/* Maintainer tool: works out which files the labs need and writes tools/vendor-manifest.json.
 * Run it only when you change a pinned version. Normal rebuilds use tools/vendor.mjs and the manifest.
 *
 *   mkdir %TEMP%\resolve && cd %TEMP%\resolve && npm init -y && npm i pyodide@0.29.3
 *   node <repo>/tools/resolve-manifest.mjs            (run it from that folder: it loads ./node_modules/pyodide)
 *
 * It starts Pyodide in Node, lets micropip install the pinned top-level packages (the same install the labs did
 * before), then records every package with its exact file URL and sha256.
 */
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";
import { pathToFileURL } from "node:url";
const { loadPyodide } = await import(pathToFileURL(path.join(process.cwd(), "node_modules/pyodide/pyodide.mjs")).href);

const here = path.dirname(fileURLToPath(import.meta.url));
const PYODIDE = "0.29.3";
const CDN = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE}/full/`;
const TOP = { anthropic: "anthropic==2.20.0", fastmcp: "fastmcp==4.2.9" };
const RUNTIME = ["pyodide.js", "pyodide.mjs", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"];
const canon = n => n.toLowerCase().replace(/[-_.]+/g, "-");
const sha = b => crypto.createHash("sha256").update(b).digest("hex");

const py = await loadPyodide({ stdout() {}, stderr() {} });
await py.loadPackage("micropip");
const freeze = JSON.parse(await py.runPythonAsync(`
import micropip, json
micropip.add_mock_package("watchfiles", "1.0.5", modules={"watchfiles": "def watch(*a, **k): pass\\n"})
${Object.values(TOP).map(r => `await micropip.install(${JSON.stringify(r)})`).join("\n")}
json.dumps({"installed": {p.name: {"version": p.version, "source": p.source} for p in micropip.list().values()},
            "lock": json.loads(micropip.freeze())["packages"]})
`));
const installed = new Map(Object.entries(freeze.installed).map(([n, v]) => [canon(n), v]));
const frozen = new Map(Object.entries(freeze.lock).map(([n, v]) => [canon(n), v]));

/* Official lock, fetched from the CDN so the recorded hashes match what vendor.mjs downloads. */
const officialBytes = Buffer.from(await (await fetch(CDN + "pyodide-lock.json")).arrayBuffer());
const official = JSON.parse(officialBytes.toString("utf8")).packages;
const offByCanon = new Map(Object.entries(official).map(([n, v]) => [canon(n), v]));

const pkgs = {};
for (const [n, meta] of installed) {
  if (n === "micropip") continue;   // added below with its own closure
  if (meta.source === "pyodide") {
    const e = offByCanon.get(n);
    if (!e) throw new Error("not in the Pyodide lock: " + n);
    pkgs[n] = { source: "pyodide", entry: e, url: CDN + e.file_name };
  } else {
    const e = frozen.get(n);
    if (!e || !/^https:\/\/files\.pythonhosted\.org\//.test(e.file_name)) throw new Error("no PyPI file for " + n);
    pkgs[n] = { source: "pypi", entry: { name: e.name, version: e.version, file_name: e.file_name.split("/").pop(), sha256: e.sha256,
      package_type: "package", install_dir: "site", imports: [], depends: e.depends.map(canon) }, url: e.file_name };
  }
}
/* micropip (kept for labs that call micropip themselves) and its dependencies from the Pyodide lock */
const addOfficial = n => {
  n = canon(n); if (pkgs[n]) return;
  const e = offByCanon.get(n); if (!e) throw new Error("not in the Pyodide lock: " + n);
  pkgs[n] = { source: "pyodide", entry: e, url: CDN + e.file_name };
  (e.depends || []).forEach(addOfficial);
};
addOfficial("micropip");

/* Drop dependencies that are not vendored (for example the watchfiles mock). The boot code installs a stub for it. */
const missing = new Set();
for (const p of Object.values(pkgs)) {
  p.entry.depends = [...new Set((p.entry.depends || []).map(canon))].filter(d => (pkgs[d] ? true : (missing.add(`${p.entry.name} -> ${d}`), false)));
}

/* Hash everything we have not got a hash for (pyodide wheels have one in the lock). */
for (const p of Object.values(pkgs)) if (!p.entry.sha256) throw new Error("no sha256 for " + p.entry.name);

const runtime = {};
for (const f of RUNTIME) {
  const b = f === "pyodide-lock.json" ? officialBytes : Buffer.from(await (await fetch(CDN + f)).arrayBuffer());
  runtime[f] = { url: CDN + f, sha256: sha(b), bytes: b.length };
}
const out = {
  pyodide: PYODIDE, top: TOP,
  generated: "by tools/resolve-manifest.mjs",
  lockInfo: JSON.parse(officialBytes.toString("utf8")).info,
  runtime,
  roots: { anthropic: ["anthropic"], fastmcp: ["fastmcp"], micropip: ["micropip"] },
  packages: Object.fromEntries(Object.entries(pkgs).sort(([a], [b]) => a.localeCompare(b)).map(([n, p]) => [n, { source: p.source, url: p.url, entry: p.entry }])),
};
fs.writeFileSync(path.join(here, "vendor-manifest.json"), JSON.stringify(out, null, 1) + "\n");
console.log(`packages: ${Object.keys(pkgs).length}; dropped dependencies: ${[...missing].join(", ") || "none"}`);


