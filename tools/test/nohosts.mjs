/* Proves that the labs use only this site. Chrome is started with a host rule that makes every name except localhost unresolvable
 * (this also covers requests made by the service worker and the Python worker, which page-level request blocking does not).
 * Each lab must reach Ready, and the page must not even try another host.
 *   node <repo>/tools/test/nohosts.mjs [lab ...]       (server on BASE, default http://localhost:8140)
 */
import { launch, BASE, LOCAL } from "./lib.mjs";
const args = process.argv.slice(2);
const labs = args.length ? args : ["messages-api", "agent-loop", "structured-output", "mcp-server"];
let fails = 0;
const ok = (c, label, extra = "") => { if (!c) fails++; console.log((c ? "PASS " : "FAIL ") + label + (extra ? "  -> " + extra : "")); };

const b = await launch(["--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE localhost , EXCLUDE 127.0.0.1"]);
for (const lab of labs) {
  const page = await b.newPage();
  const tried = new Set(), failed = [];
  const cdp = await page.createCDPSession();
  await cdp.send("Network.enable");
  cdp.on("Network.requestWillBeSent", e => { if (!LOCAL(e.request.url)) tried.add(new URL(e.request.url).host); });
  cdp.on("Network.loadingFailed", e => { if (/NAME_NOT_RESOLVED/.test(e.errorText)) failed.push(e.errorText); });
  const t0 = Date.now();
  await page.goto(`${BASE}/${lab}/index.html`, { waitUntil: "domcontentloaded" });
  let ready = true;
  try { await page.waitForFunction(() => window.__lab && window.__lab.state.ready, { timeout: 240000, polling: 250 }); } catch { ready = false; }
  ok(ready, `${lab}: reaches Ready with every other host unreachable`, ready ? (Date.now() - t0) + " ms" : "timed out");
  await new Promise(r => setTimeout(r, 1500));
  const sw = await page.evaluate(async () => { const g = await navigator.serviceWorker.getRegistration(); return !!(g && g.active && navigator.serviceWorker.controller); });
  ok(sw, `${lab}: service worker registered and controlling the page`);
  const editor = await page.evaluate(() => !!(window.__lab && window.__lab.ed && window.__lab.ed.ready) && document.querySelector(".cm-editor") != null);
  ok(tried.size === 0, `${lab}: page tried no other host`, [...tried].join(", "));
  console.log(`INFO ${lab}: CodeMirror editor loaded: ${editor}`);
  await page.close();
}
await b.close();
console.log(fails ? `${fails} FAILED` : "ALL PASSED");
