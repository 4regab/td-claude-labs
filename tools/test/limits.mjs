/* Limits and mode switches of shared/pyodide-boot.js. Run from a folder with puppeteer-core, server running (BASE).
 *   node <repo>/tools/test/limits.mjs
 */
import { launch, BASE, LOCAL } from "./lib.mjs";
let fails = 0;
const ok = (c, label, extra = "") => { if (!c) fails++; console.log((c ? "PASS " : "FAIL ") + label + (extra ? "  -> " + extra : "")); };
const b = await launch();
async function fresh(q = "") {
  const page = await b.newPage();
  await page.setRequestInterception(true);
  page.on("request", r => (LOCAL(r.url()) ? r.continue() : r.abort("blockedbyclient")));
  await page.goto(BASE + "/tools/test/boot.html" + q);
  await page.waitForFunction(() => window.__ready);
  return page;
}
{
  const page = await fresh();
  const boot = await page.evaluate(() => window.__boot({ timeoutMs: 2000, callTimeoutMs: 2000 }));
  ok(boot.mode === "worker", "default mode is worker");
  await page.evaluate(() => rt.runPythonAsync("def spin():\n    while True: pass\ndef quick():\n    return 'q'"));
  const t0 = Date.now();
  const r = await page.evaluate(() => rt.runUserCode("while True: pass", "loop.py"));
  ok(r.timedOut && !r.ok && /TimeoutError/.test(r.stderr), "runUserCode default limit stops an endless loop", `${Date.now() - t0} ms incl. rebuild`);
  const t1 = Date.now();
  const r2 = await page.evaluate(() => rt.runUserCode("while True: pass", "loop2.py"));
  ok(r2.timedOut && Date.now() - t1 >= 2000, "a second endless loop right after the rebuild also gets the full limit (rebuild time is not counted)", `${Date.now() - t1} ms`);
  const r3 = await page.evaluate(() => rt.runUserCode("import time\ntime.sleep(0.2)\nprint('ok')", "x.py", { timeoutMs: 0 }));
  ok(r3.ok && r3.stdout.trim() === "ok", "timeoutMs:0 means no limit");
  const e = await page.evaluate(async () => { try { await rt.callPython("spin"); return "no error"; } catch (e) { return e.name + ": " + e.message; } });
  ok(/^TimeoutError/.test(e), "callPython limit raises TimeoutError", e);
  ok(await page.evaluate(async () => (await rt.callPython("quick")) === "q"), "setup replayed, callPython works after the rebuild");
  await page.close();
}
{
  const page = await fresh("?worker=0");
  const boot = await page.evaluate(() => window.__boot({}));
  ok(boot.mode === "main", "?worker=0 switches to the page thread");
  ok(await page.evaluate(() => rt.runUserCode("print(1)").ok === true), "page-thread runUserCode still synchronous");
  await page.close();
}
{
  const page = await fresh();
  const boot = await page.evaluate(() => window.__boot({ worker: false, sdk: false, sim: false }));
  ok(boot.mode === "main", "worker:false switches to the page thread");
  await page.close();
}
await b.close();
console.log(fails ? `${fails} FAILED` : "ALL PASSED");
process.exit(fails ? 1 : 0);
