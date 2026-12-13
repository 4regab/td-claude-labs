/* Builds shared/vendor/codemirror/cm.js: the CodeMirror 6 editor packages in one ES module, so the labs do not load them from esm.sh.
 *
 *   node tools/vendor-codemirror.mjs
 *
 * Needs Node 18+ and npm (it installs the pinned packages and esbuild in a temporary folder, nothing is added to the repo's dependencies).
 * Output: shared/vendor/codemirror/cm.js          exports: state, view, language, commands, python, highlight, autocomplete
 *         shared/vendor/codemirror/LICENSES.txt   license text of every package inside the bundle (all MIT)
 *         shared/vendor/codemirror/SHA256SUMS.txt checksum of cm.js (feeds the VENDOR_ID in sw.js)
 *
 * Use it like this (this is what editor.js needs, instead of the six esm.sh imports):
 *   const m = await import("../vendor/codemirror/cm.js");
 *   return { S: m.state, W: m.view, L: m.language, C: m.commands, P: m.python, H: m.highlight, A: m.autocomplete };
 */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import crypto from "node:crypto";
import { execSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { updateVendorId } from "./vendor-id.mjs";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const out = path.join(root, "shared", "vendor", "codemirror");
const PINS = { "@codemirror/state": "6.7.6", "@codemirror/view": "6.44.3", "@codemirror/language": "6.13.1", "@codemirror/commands": "6.11.2",
  "@codemirror/lang-python": "6.2.1", "@lezer/highlight": "1.2.5", "@codemirror/autocomplete": "6.20.4", esbuild: "0.28.2" };
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "cm-vendor-"));
const run = c => execSync(c, { cwd: tmp, stdio: "pipe", shell: true }).toString();

fs.writeFileSync(path.join(tmp, "package.json"), JSON.stringify({ name: "cm", private: true, type: "module" }));
run(`npm i --no-audit --no-fund --save-exact ${Object.entries(PINS).map(([n, v]) => `${n}@${v}`).join(" ")}`);
fs.writeFileSync(path.join(tmp, "entry.js"), [["state", "@codemirror/state"], ["view", "@codemirror/view"], ["language", "@codemirror/language"],
  ["commands", "@codemirror/commands"], ["python", "@codemirror/lang-python"], ["highlight", "@lezer/highlight"], ["autocomplete", "@codemirror/autocomplete"]]
  .map(([n, p]) => `export * as ${n} from "${p}";`).join("\n") + "\n");
run("npx esbuild entry.js --bundle --format=esm --minify --target=es2022 --legal-comments=none --metafile=meta.json --outfile=cm.js");

fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(out, { recursive: true });
fs.copyFileSync(path.join(tmp, "cm.js"), path.join(out, "cm.js"));

/* every package that ended up in the bundle (the ones esbuild read), with its license */
const meta = JSON.parse(fs.readFileSync(path.join(tmp, "meta.json"), "utf8"));
const pkgs = new Set();
for (const f of Object.keys(meta.inputs)) { const m = /node_modules\/((?:@[^/]+\/)?[^/]+)\//.exec(f.replace(/\\/g, "/")); if (m) pkgs.add(m[1]); }
const text = [...pkgs].sort().map(p => {
  const dir = path.join(tmp, "node_modules", p);
  const pj = JSON.parse(fs.readFileSync(path.join(dir, "package.json"), "utf8"));
  const lf = fs.readdirSync(dir).find(f => /^licen[cs]e/i.test(f));
  return `==== ${p} ${pj.version} (${pj.license})\n${lf ? fs.readFileSync(path.join(dir, lf), "utf8").trim() : "(no license file in the package)"}\n`;
}).join("\n");
fs.writeFileSync(path.join(out, "LICENSES.txt"), `Licenses of the packages bundled in cm.js. Built by tools/vendor-codemirror.mjs.\n\n${text}`);
const sum = crypto.createHash("sha256").update(fs.readFileSync(path.join(out, "cm.js"))).digest("hex");
fs.writeFileSync(path.join(out, "SHA256SUMS.txt"), `${sum}  codemirror/cm.js\n`);
fs.rmSync(tmp, { recursive: true, force: true });
console.log(`cm.js ${(fs.statSync(path.join(out, "cm.js")).size / 1024).toFixed(0)} KB, ${pkgs.size} packages, VENDOR_ID ${updateVendorId(root)}`);

