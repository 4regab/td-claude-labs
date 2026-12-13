/* Service worker checks (offline, update path, registration on every page). Serves nothing itself:
 *   node tools/test/serve.mjs 8202 --gzip --root <copy of the site>      (the test edits files in that copy)
 *   node tools/test/sw-test.mjs <copy of the site>                       BASE=http://localhost:8202
 * The copy needs: sw.js, shared/, tools/test/boot.html.
 */
import fs from "node:fs";
import path from "node:path";
import { launch, BASE, sleep } from "./lib.mjs";
const site = path.resolve(process.argv[2]);
let fails = 0;
const ok = (c, label, extra = "") => { if (!c) fails++; console.log((c ? "PASS " : "FAIL ") + label + (extra ? "  -> " + extra : "")); };
const edit = (f, fn) => { const p = path.join(site, f); fs.writeFileSync(p, fn(fs.readFileSync(p, "utf8"))); };
const stats = async reset => { const r = await fetch(`${BASE}/__stats${reset ? "/reset" : ""}`); return reset ? null : r.json(); };
const cacheInfo = page => page.evaluate(async () => {
  const out = {}; for (const k of await caches.keys()) out[k] = (await (await caches.open(k)).keys()).length;
  const reg = await navigator.serviceWorker.getRegistration();
  return { caches: out, controlled: !!navigator.serviceWorker.controller, active: reg && reg.active && reg.active.scriptURL };
});
const OPTS = { sdk: false, sim: false };   // the runtime files only: enough to fill the vendor cache

const b = await launch();
const page = await b.newPage();
const visit = async (label, { offline = false } = {}) => {
  await page.setOfflineMode(offline);
  await stats(true);
  const t0 = Date.now();
  await page.goto(BASE + "/tools/test/boot.html", { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => window.__ready);
  const r = await page.evaluate(o => window.__boot(o), OPTS);
  const s = await stats(false);
  const vendorReq = Object.keys(s.files).filter(f => f.includes("/shared/vendor/")).length;
  console.log(`  [${label}] ready ${Date.now() - t0} ms, ${s.requests} requests, ${(s.bytes / 1048576).toFixed(1)} MB, vendor files fetched ${vendorReq}, marker "${await page.evaluate(() => document.title)}"`);
  await sleep(2500);   // the page tells the worker which files it used
  return { r, s, vendorReq };
};
const swVer = () => fs.readFileSync(path.join(site, "sw.js"), "utf8").match(/SHELL_VERSION = "([^"]*)"/)[1];
const vendorId = () => fs.readFileSync(path.join(site, "sw.js"), "utf8").match(/VENDOR_ID = "([^"]*)"/)[1];

/* 1. first visit */
let v = await visit("first visit");
ok(v.r.mode === "worker" && v.vendorReq > 3, "first visit downloads the runtime from this site", v.vendorReq + " vendor files");
let ci = await cacheInfo(page);
ok(ci.controlled && ci.caches[`labs-vendor-${vendorId()}`] > 3 && ci.caches[`labs-shell-${swVer()}`] >= 1, "service worker controls the page and filled its caches", JSON.stringify(ci.caches));

/* 2. repeat, then offline */
v = await visit("repeat visit");
ok(v.vendorReq === 0, "repeat visit takes the runtime from the cache (0 vendor requests to the server)");
v = await visit("offline visit", { offline: true });
ok(v.r.mode === "worker" && v.s.requests === 0, "offline visit reaches Ready with 0 network requests");

/* 3. the page changes on the server: online visit shows the new page, then offline shows the newest cached one */
edit("tools/test/boot.html", t => t.replace("<title>pyodide-boot test page</title>", "<title>page B</title>"));
v = await visit("online after page edit");
ok(await page.evaluate(() => document.title) === "page B" && v.vendorReq === 0, "edited page shows at once (network first), runtime still from cache");
v = await visit("offline after page edit", { offline: true });
ok(await page.evaluate(() => document.title) === "page B", "offline shows the newest cached page B");

/* 4. new SHELL_VERSION: old shell cache removed, vendor cache kept, runtime not downloaded again */
const oldShell = `labs-shell-${swVer()}`;
edit("sw.js", t => t.replace(/SHELL_VERSION = "[^"]*"/, 'SHELL_VERSION = "3"'));
await page.setOfflineMode(false);
await page.goto(BASE + "/tools/test/boot.html"); await page.waitForFunction(() => window.__ready);
await page.evaluate(() => navigator.serviceWorker.getRegistration().then(r => r.update()));
await sleep(3000);
await page.goto(BASE + "/tools/test/boot.html"); await page.waitForFunction(() => window.__ready);
v = await visit("after SHELL_VERSION 3");
ci = await cacheInfo(page);
ok(ci.caches["labs-shell-3"] >= 1 && !(oldShell in ci.caches), "new shell cache labs-shell-3 exists and the old one is deleted", JSON.stringify(ci.caches));
ok(ci.caches[`labs-vendor-${vendorId()}`] > 3 && v.vendorReq === 0, "vendor cache survived the shell update, nothing downloaded again");

/* 5. new VENDOR_ID (a vendored file changed): the old vendor cache is deleted and the new one fills */
const oldVendor = `labs-vendor-${vendorId()}`;
edit("sw.js", t => t.replace(/VENDOR_ID = "[^"]*"/, 'VENDOR_ID = "testtest0001"'));
await page.goto(BASE + "/tools/test/boot.html"); await page.waitForFunction(() => window.__ready);
await page.evaluate(() => navigator.serviceWorker.getRegistration().then(r => r.update()));
await sleep(3000);
v = await visit("after VENDOR_ID change");
ci = await cacheInfo(page);
ok(!(oldVendor in ci.caches) && ci.caches["labs-vendor-testtest0001"] > 3 && v.vendorReq > 3, "old vendor cache deleted, new one filled from the server", JSON.stringify(ci.caches));
v = await visit("offline after VENDOR_ID change", { offline: true });
ok(v.s.requests === 0, "offline works again after the vendor update");

await b.close();
console.log(fails ? `${fails} FAILED` : "ALL PASSED");
process.exit(fails ? 1 : 0);
