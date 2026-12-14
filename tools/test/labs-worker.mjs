/* Runs every lab's own checks in the default (worker) mode: loads the page, waits for Ready, then for each task puts the
 * reference solution in main.py, runs it in the terminal and presses Check. Also counts requests to other hosts.
 *   node <repo>/tools/test/labs-worker.mjs [lab ...] [--page-thread]     (server on BASE, default http://localhost:8140)
 * Not a typing test (the labs' own e2e scripts type the code). It proves the page-to-worker calls the lab pages make
 * (runUserCode, callPython, runPythonAsync, writeFile, simReset) work in worker mode. Add --page-thread to run the same thing on the page thread.
 */
import { launch, BASE, sleep, LOCAL } from "./lib.mjs";
const args = process.argv.slice(2).filter(a => !a.startsWith("--"));
const labs = args.length ? args : ["messages-api", "agent-loop", "structured-output", "mcp-server", "model-cost", "eval-debugging", "security-guardrails"];
const q = process.argv.includes("--page-thread") ? "?worker=0" : "";
let fails = 0;
const ok = (c, label, extra = "") => { if (!c) fails++; console.log((c ? "PASS " : "FAIL ") + label + (extra ? "  -> " + extra : "")); };

const b = await launch();
for (const lab of labs) {
  const page = await b.newPage();
  const foreign = new Set(), errs = [];
  await page.setRequestInterception(true);
  page.on("request", r => { if (LOCAL(r.url())) r.continue(); else { foreign.add(new URL(r.url()).host); r.abort("blockedbyclient"); } });
  page.on("pageerror", e => errs.push(e.message));
  const t0 = Date.now();
  await page.goto(`${BASE}/${lab}/index.html${q}`, { waitUntil: "domcontentloaded" });
  try { await page.waitForFunction(() => window.__lab && window.__lab.state.ready, { timeout: 240000, polling: 250 }); }
  catch { ok(false, `${lab}: Ready`, "timed out"); await page.close(); continue; }
  const mode = await page.evaluate(() => window.__lab.rt().mode);
  ok(true, `${lab}: Ready in ${mode} mode`, (Date.now() - t0) + " ms");
  const n = await page.evaluate(() => window.__lab.tasks.length);
  const bad = []; let probes = 0;
  for (let i = 1; i <= n; i++) {
    const r = await page.evaluate(async i => {
      const L = window.__lab, t = L.tasks[i - 1];
      L.gotoStep(i);
      if (t.predict) L.lockPredict(i, [].concat(t.predict.answer)[0]);   /* PRIMM Predict: Check stays off until a prediction is locked in */
      if (t.solution) L.setMain(t.solution);
      if (t.final && !t.solution) { /* summary task: no code */ }
      const main = L.cfg.mainFile || "main.py";
      if (t.solution && !t.noRun) { try { await L.term.exec(L.cfg.id === "mcp-server" ? `fastmcp run ${main}` : `python ${main}`); } catch (e) {} await new Promise(r => setTimeout(r, 4000)); }
      let answer = typeof t.answer === "string" ? t.answer : null;
      if (answer == null && t.answerFromSolution) answer = String(await L.rt().callPython(L.cfg.expectedFn || "lab_expected", t.solution));
      /* t.test.rpc: [[method, paramsJson], ...] sent through lab_rpc before the check, which is what the MCP Inspector buttons do */
      const rpcs = t.test?.rpc || (L.cfg.id === "mcp-server" && i === 4 && !t.test ? [["call", JSON.stringify({ name: "get_exam_info", arguments: { code: "CLF-C02" } })]] : []);
      for (const [m, p] of rpcs) await L.rt().callPython("lab_rpc", m, p);
      const tryAnswers = [];
      if (t.question) {
        if (t.question.type === "radio") tryAnswers.push(...t.question.options.map(o => o[0])); else tryAnswers.push(answer);
      } else tryAnswers.push("");
      let last = null;
      for (const a of tryAnswers) {
        if (t.question) {
          if (t.question.type === "radio") { const el = document.querySelector(`input[name=q${i}][value="${a}"]`); if (el) { el.checked = true; el.dispatchEvent(new Event("change", { bubbles: true })); } L.state.answers[i] = a; }
          else { const el = document.querySelector(`#q${i}`); if (el) { el.value = a; el.dispatchEvent(new Event("input", { bubbles: true })); } L.state.answers[i] = a; }
        }
        await L.runCheck();
        if (L.state.passed.has(i)) {
          /* PRIMM open_edit: task.test = { alt: [other correct main files], bad: [main files that must fail] }. Proves the
             check judges behaviour (any correct code passes) and is not a rubber stamp (wrong or unfinished code fails). */
          const probs = [], res = () => (document.querySelector("#resultHost")?.textContent || "").trim().slice(0, 200);
          for (const [kind, codes] of [["alt", t.test?.alt || []], ["bad", t.test?.bad || []]]) {
            for (const [j, code] of codes.entries()) {
              L.state.passed.delete(i); L.setMain(code); await L.runCheck();
              if (kind === "alt" && !L.state.passed.has(i)) probs.push(`alt ${j + 1} should pass: ${res()}`);
              if (kind === "bad" && L.state.passed.has(i)) probs.push(`bad ${j + 1} should fail but passed`);
            }
          }
          if (t.test) { L.state.passed.delete(i); L.setMain(t.solution); await L.runCheck(); }
          return probs.length ? { pass: false, last: probs.join("; ") } : { pass: true, a, probes: (t.test?.alt?.length || 0) + (t.test?.bad?.length || 0) };
        }
        last = document.querySelector("#resultHost") ? document.querySelector("#resultHost").textContent.trim().slice(0, 300) : "";
      }
      return { pass: false, last };
    }, i);
    if (!r.pass) bad.push(`${i}: ${r.last}`); else probes += r.probes || 0;
  }
  ok(bad.length === 0, `${lab}: all ${n} tasks pass with the reference solution` + (probes ? ` (+${probes} alt/bad probes)` : ""), bad.join(" | "));
  ok(errs.length === 0, `${lab}: no page errors`, errs.join(" | ").slice(0, 300));
  console.log(`INFO ${lab}: hosts blocked: ${[...foreign].join(", ") || "none"}`);
  await page.close();
}
await b.close();
console.log(fails ? `${fails} FAILED` : "ALL PASSED");
