/* Worker-mode and fastmcp checks for shared/pyodide-boot.js. Run from a folder with puppeteer-core, server on :8140.
 *   node <repo>/tools/test/worker.mjs
 * Checks: boot in a worker, sync-free page during a busy loop, runUserCode, callPython shim, sim log events,
 * time limit, interrupt() with replay of setup, fastmcp loads with only vendored files, everything with non-localhost blocked.
 */
import { launch, BASE, sleep, LOCAL } from "./lib.mjs";
let fails = 0;
const ok = (c, label, extra = "") => { if (!c) fails++; console.log((c ? "PASS " : "FAIL ") + label + (extra ? "  -> " + extra : "")); };

const b = await launch();
async function fresh() {
  const page = await b.newPage();
  const blocked = new Set();
  await page.setRequestInterception(true);
  page.on("request", r => { if (LOCAL(r.url())) r.continue(); else { blocked.add(r.url()); r.abort("blockedbyclient"); } });
  page.on("pageerror", e => console.log("pageerror", e.message));
  await page.goto(BASE + "/tools/test/boot.html");
  await page.waitForFunction(() => window.__ready);
  return { page, blocked };
}

/* ---- anthropic lab runtime in a worker ---- */
{
  const { page, blocked } = await fresh();
  const boot = await page.evaluate(() => window.__boot({ timeoutMs: 0 }));   // worker mode is the default
  ok(boot.mode === "worker", "worker mode is the default", boot.ms + " ms");
  ok(await page.evaluate(() => typeof window.rt.pyodide === "object" && window.rt.pyodide.globals && true), "rt.pyodide shim exists");

  await page.evaluate(async () => {
    await rt.writeFile("scenarios.py", "VALUE = 41\n");
    await rt.runPythonAsync("import sys\nsys.path.insert(0, '/home/pyodide')\nimport scenarios\ndef lab_check(x):\n    return str(scenarios.VALUE + int(x))");
    window.__sim = []; rt.onSimLog(e => window.__sim.push(e));
  });
  const r1 = await page.evaluate(() => rt.runUserCode("import anthropic\nc = anthropic.Anthropic(api_key='x')\nm = c.messages.create(model='claude-opus-5-5', max_tokens=50, messages=[{'role':'user','content':'hi'}])\nprint('stop', m.stop_reason)\nresult = 7", "main.py"));
  ok(r1.ok && /stop end_turn/.test(r1.stdout), "runUserCode runs the real SDK against claude_sim", JSON.stringify(r1).slice(0, 120));
  ok(await page.evaluate(() => window.__sim.length === 1 && window.__sim[0].status === 200), "sim log event reached the page");
  ok(await page.evaluate(async () => (await rt.runPython("_user_ns['result']")) === 7), "_user_ns readable with await");
  ok(await page.evaluate(async () => (await rt.pyodide.globals.get("lab_check")("1")) === "42"), "rt.pyodide.globals.get(fn) shim returns a Promise");
  ok(await page.evaluate(async () => (await rt.callPython("lab_check", "2")) === "43"), "callPython");
  ok(await page.evaluate(async () => (await rt.readFile("scenarios.py")).includes("41")), "readFile");

  const bad = await page.evaluate(() => rt.runUserCode("raise ValueError('boom')", "main.py"));
  ok(!bad.ok && /ValueError: boom/.test(bad.stderr), "errors in learner code come back as {ok:false, stderr}");

  /* the page keeps running while Python is busy */
  const busy = await page.evaluate(async () => {
    const p = rt.runUserCode("import time\nt=time.time()\nwhile time.time()-t < 2.5: pass\nprint('done')", "loop.py");
    let ticks = 0; const t0 = performance.now(); while (performance.now() - t0 < 1500) { await new Promise(r => setTimeout(r, 50)); ticks++; }
    const r = await p; return { ticks, ok: r.ok };
  });
  ok(busy.ticks > 15 && busy.ok, "page timers keep ticking during a 2.5 s Python loop", JSON.stringify(busy));

  const t0 = Date.now();
  const to = await page.evaluate(() => rt.runUserCode("while True: pass", "forever.py", { timeoutMs: 1500 }));
  ok(to.timedOut && !to.ok && /TimeoutError/.test(to.stderr), "time limit stops an endless loop", `${Date.now() - t0} ms incl. restart`);
  ok(await page.evaluate(async () => (await rt.pyodide.globals.get("lab_check")("3")) === "44"), "setup (files + runPythonAsync) replayed after the restart");
  const r2 = await page.evaluate(() => rt.runUserCode("print('alive')", "main.py"));
  ok(r2.ok && r2.stdout.trim() === "alive", "runtime usable after the restart");
  ok(await page.evaluate(async () => { const s = []; rt.onSimLog(e => s.push(e)); await rt.runUserCode("import anthropic\nanthropic.Anthropic(api_key='x').messages.create(model='claude-opus-5-5', max_tokens=5, messages=[{'role':'user','content':'x'}])", "m.py"); return s.length === 1; }), "sim log still flows after the restart");

  const stopPromise = await page.evaluate(async () => {
    const run = rt.runUserCode("while True: pass", "forever.py");
    await new Promise(r => setTimeout(r, 800));
    const t = performance.now(); await rt.interrupt(); const took = Math.round(performance.now() - t);
    const r = await run; return { stopped: r.stopped, ok: r.ok, took };
  });
  ok(stopPromise.stopped === true && !stopPromise.ok, "interrupt() ends the running code", `restart ${stopPromise.took} ms`);
  console.log("restart events:", JSON.stringify(await page.evaluate(() => window.__events.filter(e => e[0] === "restart"))));
  ok(blocked.size === 0, "no request left this site (non-localhost blocked): " + ([...blocked].join(", ") || "none"));
  await page.close();
}

/* ---- fastmcp runtime (no anthropic) ---- */
{
  const { page, blocked } = await fresh();
  for (const worker of [false, true]) {
    const boot = await page.evaluate(w => window.__boot({ sdk: false, sim: false, packages: ["fastmcp==4.2.9"], worker: w }), worker);
    const out = await page.evaluate(async () => {
      try {
        const v = await rt.runPythonAsync("import fastmcp\nfrom fastmcp import FastMCP, Client\nmcp = FastMCP('t')\n@mcp.tool\nasync def add(a: int, b: int) -> int:\n    return a + b\nasync def go():\n    async with Client(mcp) as c:\n        r = await c.call_tool('add', {'a': 2, 'b': 3})\n        return f'{fastmcp.__version__} {r.data}'\nawait go()");
        return { ok: true, stdout: String(v) };
      } catch (e) { return { ok: false, stderr: String(e).slice(-300) }; }
    });
    ok(boot.mode === (worker ? "worker" : "main") && out.ok && /4\.2\.9 5/.test(out.stdout), `fastmcp 4.2.9 in-memory client call (${worker ? "worker" : "page thread"})`, (boot.ms + " ms; " + (out.stdout || out.stderr)).replace(/\n/g, " ").slice(0, 160));
    await page.reload(); await page.waitForFunction(() => window.__ready);
  }
  ok(blocked.size === 0, "no request left this site (non-localhost blocked): " + ([...blocked].join(", ") || "none"));
}
await b.close();
console.log(fails ? `${fails} FAILED` : "ALL PASSED");
process.exit(fails ? 1 : 0);




