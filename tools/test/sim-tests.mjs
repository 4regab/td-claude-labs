/* Runs shared/claude_sim/tests inside the Web Worker runtime (and on the page thread with --main).
 *   node <repo>/tools/test/sim-tests.mjs [--main]  > shared/claude_sim/tests/pyodide-worker-test-output.txt
 */
import fs from "node:fs";
import path from "node:path";
import { launch, BASE, LOCAL } from "./lib.mjs";
import { fileURLToPath } from "node:url";
const tests = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../shared/claude_sim/tests");
const worker = !process.argv.includes("--main");
const b = await launch(); const page = await b.newPage();
await page.setRequestInterception(true);
page.on("request", r => LOCAL(r.url()) ? r.continue() : r.abort("blockedbyclient"));
await page.goto(BASE + "/tools/test/boot.html");
await page.waitForFunction(() => window.__ready);
await page.evaluate(w => window.__boot({ worker: w }), worker);
const files = { "test_claude_sim.py": fs.readFileSync(path.join(tests, "test_claude_sim.py"), "utf8"), "test_cache_effort_batches.py": fs.readFileSync(path.join(tests, "test_cache_effort_batches.py"), "utf8"), "run_tests.py": fs.readFileSync(path.join(tests, "run_tests.py"), "utf8") };
const out = await page.evaluate(async files => {
  const lines = [];
  await rt.runPythonAsync("import os; os.makedirs('/home/pyodide/sim_tests', exist_ok=True)");
  for (const [n, s] of Object.entries(files)) await rt.writeFile("/home/pyodide/sim_tests/" + n, s);
  const r = await rt.runUserCode(`
import sys
sys.path.insert(0, "/home/pyodide/sim_tests")
import platform, anthropic
print("Pyodide Python", platform.python_version(), "| anthropic", anthropic.__version__, "| runtime mode: ${"$"}{MODE}")
exec(open("/home/pyodide/sim_tests/run_tests.py").read(), {"__name__": "__main__", "__file__": "/home/pyodide/sim_tests/run_tests.py"})
`.replace("${MODE}", window.rt.mode), "run_tests_wrapper.py");
  let a; try { a = await rt.runPythonAsync(`import test_claude_sim; await test_claude_sim.async_smoke(); "async_smoke OK"`); } catch (e) { a = "async_smoke FAILED: " + String(e.message).slice(-300); }
  return { r, a };
}, files);
console.log(out.r.stdout + out.r.stderr + "\n" + out.a);
await b.close();
process.exit(out.r.ok && /OK/.test(out.a) ? 0 : 1);

