/* pyodide-boot.js: shared loader for the labs (Claude labs and, with packages: ["fastmcp==4.2.9"], the MCP lab).
 *
 *   import { bootPyodide } from "../shared/pyodide-boot.js";
 *   const rt = await bootPyodide({ onProgress: p => ..., onStdout: s => ..., onStderr: s => ... });
 *   rt.onSimLog(entry => ...);                       // every simulated API request and response
 *   await rt.runPythonAsync(scenarioSource);         // registers scenarios
 *   const r = await rt.runUserCode(code, "main.py"); // {ok, stdout, stderr}
 *
 * Python 3.13 (Pyodide 0.29.3). Everything loads from this site (shared/vendor/), never from a CDN or PyPI.
 * A service worker (sw.js at the site root) keeps the runtime for repeat and offline visits.
 * See shared/RUNTIME.md for the design, the options and the measurements.
 *
 * Two modes, same functions:
 *   worker: true (default)   Python runs in a Web Worker. Every call returns a Promise, so always use await. The page never
 *                            freezes. rt.interrupt() and the time limit (timeoutMs) stop runaway code by rebuilding the worker.
 *                            rt.pyodide only has globals.get(name), which returns a function that returns a Promise.
 *   worker: false            Python runs on the page thread. Calls are synchronous, as in the first version. A long loop freezes
 *                            the tab and cannot be stopped. For old pages that do not await, and for debugging.
 *   Add ?worker=0 or ?worker=1 to a lab's URL to override the mode without editing the page.
 */
import { initRuntime, PYODIDE_VERSION, ANTHROPIC_VERSION } from "./py-core.js";
export { PYODIDE_VERSION, ANTHROPIC_VERSION };

const INDEX_URL = new URL("./vendor/pyodide/", import.meta.url).href;
const SIM_BASE = new URL("./claude_sim/", import.meta.url).href;
const SW_URL = new URL("../sw.js", import.meta.url).href;
const sleep = ms => new Promise(r => setTimeout(r, ms));

/* ---------- offline support: register sw.js, wait until it controls the page, remember this page's files ---------- */
let swState = "off";
export async function registerOffline() {
  if (swState !== "off") return swState;
  if (!("serviceWorker" in navigator) || !(isSecureContext)) return (swState = "unsupported");
  try {
    await navigator.serviceWorker.register(SW_URL);
    await Promise.race([navigator.serviceWorker.ready, sleep(4000)]);
    if (!navigator.serviceWorker.controller) {          // first visit: the worker takes control a moment after it activates
      await Promise.race([new Promise(r => navigator.serviceWorker.addEventListener("controllerchange", r, { once: true })), sleep(1500)]);
    }
    swState = navigator.serviceWorker.controller ? "active" : "registered";
  } catch (e) { console.warn("[pyodide-boot] service worker not available:", e); swState = "failed"; }
  return swState;
}
/* Tell the service worker which files this page loaded, so the page itself works offline next time. */
function rememberPage() {
  const c = navigator.serviceWorker && navigator.serviceWorker.controller;
  if (!c) return;
  const urls = [location.href, ...performance.getEntriesByType("resource").map(e => e.name)].filter(u => u.startsWith(location.origin));
  c.postMessage({ type: "cache-urls", urls });
}

/* Steps and their share of the progress bar. secs is a rough duration used to creep the bar between real events. */
const STEPS = [
  { key: "py",  text: `Loading Python (Pyodide ${PYODIDE_VERSION})`, from: 0,  to: 40, secs: 5 },
  { key: "pip", text: `Installing the Anthropic SDK ${ANTHROPIC_VERSION}`, from: 40, to: 92, secs: 8 },
  { key: "sim", text: "Starting the Claude simulator", from: 92, to: 100, secs: 2 },
];

const pretty = r => r.replace(/==/, " ");

/**
 * @param {object} o
 * @param {(p:{stage:string, step:number, steps:number, text:string, percent:number})=>void} [o.onProgress]
 * @param {(line:string)=>void} [o.onStdout]  called per line of Python print() output
 * @param {(line:string)=>void} [o.onStderr]
 * @param {string[]} [o.packages]  extra pinned requirements, e.g. ["fastmcp==4.2.9"]. Vendored ones load from this site;
 *                                 others fall back to micropip and PyPI (needs the network).
 * @param {string[]} [o.pyodidePackages]  extra packages from the vendored lock (only what tools/vendor-manifest.json lists)
 * @param {boolean} [o.sdk=true]  load the real anthropic SDK
 * @param {boolean} [o.sim=true]  load claude_sim and call install()
 * @param {boolean} [o.micropip=false]  load micropip even if every package is vendored (the page calls micropip itself)
 * @param {string[]} [o.stubs]  browser stand-ins for modules that cannot run here. Default ["watchfiles","fcntl"] when fastmcp is requested.
 * @param {boolean} [o.worker=true]  run Python in a Web Worker (see the top of this file). false = page thread
 * @param {number} [o.timeoutMs=30000]  worker mode: default time limit for runUserCode in ms. 0 means none.
 * @param {number} [o.callTimeoutMs=30000]  worker mode: time limit for callPython (the lab checks) in ms. 0 means none.
 * @param {(e:{phase:"start"|"ready"|"failed", reason:string})=>void} [o.onRestart]  worker mode: the worker was stopped and is being rebuilt
 * @param {boolean} [o.offline=true]  register the service worker for repeat and offline visits
 */
export async function bootPyodide(o = {}) {
  const { onProgress = () => {}, onStdout = () => {}, onStderr = () => {}, packages = [], pyodidePackages = [], sdk = true, sim = true,
    micropip = false, timeoutMs: defaultTimeout = 30000, callTimeoutMs = 30000, onRestart = () => {}, offline = true } = o;
  const urlFlag = new URLSearchParams(location.search).get("worker");
  let useWorker = urlFlag != null ? urlFlag !== "0" : o.worker !== false;
  if (useWorker && typeof Worker === "undefined") { console.warn("[pyodide-boot] Web Workers are not available, using the page thread"); useWorker = false; }

  const stepsAll = [
    STEPS[0],
    { ...STEPS[1], text: sdk ? STEPS[1].text : `Installing ${packages.map(pretty).join(", ") || "packages"}`,
      secs: packages.some(p => /fastmcp/i.test(p)) ? 12 : STEPS[1].secs },
    STEPS[2],
  ];
  const steps = stepsAll.filter(s => (s.key !== "pip" || sdk || packages.length || pyodidePackages.length || micropip) && (s.key !== "sim" || sim));
  let pct = 0, timer = null;
  const report = (s, n) => onProgress({ stage: s.key, step: n + 1, steps: steps.length, percent: Math.round(pct),
    text: `Step ${n + 1} of ${steps.length}: ${s.text}, about ${s.secs} s` });
  const begin = n => {                                  // creep the bar toward the end of the step
    const s = steps[n]; if (!s) return; clearInterval(timer); pct = s.from; report(s, n);
    const t0 = Date.now();
    timer = setInterval(() => {
      const k = Math.min(1, (Date.now() - t0) / (s.secs * 1000));
      pct = s.from + (s.to - s.from) * 0.95 * (1 - Math.pow(1 - k, 2)); report(s, n);
    }, 250);
  };
  const stop = () => clearInterval(timer);
  const stepIndex = key => steps.findIndex(s => s.key === key);

  const listeners = new Set();
  const emit = json => {
    const entry = JSON.parse(json);
    listeners.forEach(cb => { try { cb(entry); } catch (e) { console.error(e); } });
    if (typeof globalThis.dispatchEvent === "function" && typeof CustomEvent === "function")
      globalThis.dispatchEvent(new CustomEvent("claude-sim-log", { detail: entry }));
  };
  const cfg = { indexURL: INDEX_URL, simBase: SIM_BASE, sdk, sim, packages, pyodidePackages, micropip, stubs: o.stubs, anthropicVersion: ANTHROPIC_VERSION };

  try {
    if (offline) await registerOffline();               // first, so the runtime files below are cached as they arrive
    begin(0);
    const version = { pyodide: PYODIDE_VERSION, anthropic: sdk ? ANTHROPIC_VERSION : null, packages: [...packages] };
    const common = { version, onSimLog(cb) { listeners.add(cb); return () => listeners.delete(cb); } };
    let rt;

    if (!useWorker) {
      /* ---------------- main-thread mode: the original synchronous API ---------------- */
      const core = await initRuntime(cfg, {
        onStep: key => begin(Math.max(0, stepIndex(key))), onStdout, onStderr, onSim: emit });
      rt = {
        ...common, mode: "main", pyodide: core.py,
        runPython: core.runPython, runPythonAsync: core.runPythonAsync,
        /** Write a file into the learner's home folder (the working directory of runUserCode). */
        writeFile: core.writeFile, readFile: core.readFile,
        /** Run source as `python <filename>`. Returns {ok, stdout, stderr}. Never throws for errors in the learner's code.
         *  Afterwards the file's variables are in the Python dict `_user_ns` (use runPython to read them in checks).
         *  opts.timeoutMs is ignored on the page thread (it cannot be interrupted). */
        runUserCode: (source, filename = "main.py") => core.runUserCode(source, filename),
        /** Call a function you defined in Python with runPythonAsync and return its value as a JS value. */
        callPython: core.callPython,
        simLog: core.simLog, simReset: core.simReset,
        /** Not possible on the page thread. Use worker mode. Returns false. */
        interrupt: async () => false,
        destroy: () => {},
      };
    } else {
      /* ---------------- worker mode: every call is a Promise ---------------- */
      let worker = null, nextId = 1, pending = new Map();
      const journal = [];          // setup calls (writeFile, runPython, runPythonAsync) replayed after a restart
      const stopped = () => Object.assign(new Error("Python was stopped"), { name: "PythonStopped" });

      const start = (progressive) => new Promise((resolve, reject) => {
        const w = new Worker(new URL("./py-worker.js", import.meta.url), { type: "module" });
        worker = w;
        const fail = e => { reject(e); if (worker === w) { w.terminate(); worker = null; dropPending(); } };
        w.onerror = ev => fail(new Error("The Python worker could not start" + (ev && ev.message ? ": " + ev.message : "")));
        w.onmessage = ({ data: m }) => {
          if (worker !== w) return;
          if (m.type === "step") { if (progressive) begin(Math.max(0, stepIndex(m.key))); }
          else if (m.type === "stdout") onStdout(m.line);
          else if (m.type === "stderr") onStderr(m.line);
          else if (m.type === "sim") emit(m.json);
          else if (m.id != null) {
            const p = pending.get(m.id); if (!p) return; pending.delete(m.id);
            m.ok ? p.resolve(m.value) : p.reject(Object.assign(new Error(m.error.message), { name: m.error.name || "Error" }));
          }
        };
        const id = nextId++;
        pending.set(id, { resolve: v => { w.onerror = () => { if (worker === w) restart("crash").catch(() => {}); }; resolve(v); }, reject: e => { fail(e); } });
        w.postMessage({ id, op: "boot", args: [cfg] });
      });
      const call = (op, ...args) => {
        const w = worker;
        if (!w) return Promise.reject(stopped());
        return new Promise((resolve, reject) => { const id = nextId++; pending.set(id, { resolve, reject }); w.postMessage({ id, op, args }); });
      };
      const dropPending = () => { const p = pending; pending = new Map(); p.forEach(x => x.reject(stopped())); };

      let restarting = null;
      const restart = reason => {
        if (restarting) return restarting;
        onRestart({ phase: "start", reason });
        if (worker) worker.terminate();
        worker = null; dropPending();
        restarting = (async () => {
          try {
            await start(false);
            for (const j of journal) { try { await call(j.op, ...j.args); } catch (e) { console.warn("[pyodide-boot] replay failed:", j.op, e.message); } }
            onRestart({ phase: "ready", reason });
          } catch (e) { onRestart({ phase: "failed", reason: String(e.message || e) }); throw e; }
          finally { restarting = null; }
        })();
        return restarting;
      };
      const afterRestart = async fn => { while (restarting) await restarting.catch(() => {}); return fn(); };
      const remember = (op, args, key) => {
        const i = key ? journal.findIndex(j => j.key === key) : -1;
        if (i >= 0) journal[i].args = args; else journal.push({ op, args, key });
      };

      await start(true);

      /* Runs fn() (one call to the worker) with a time limit. On timeout the worker is rebuilt and TIMED_OUT is returned.
         The clock starts after any rebuild that is still going, so waiting for a restart never counts. */
      const TIMED_OUT = Symbol("timed out");
      const withLimit = async (limit, fn) => {
        await afterRestart(() => {});
        const run = fn();
        if (!(limit > 0)) return run;
        let timer2;
        const clock = new Promise(res => { timer2 = setTimeout(() => res(TIMED_OUT), limit); });
        try {
          const r = await Promise.race([run, clock]);
          if (r !== TIMED_OUT) return r;
          run.catch(() => {});
          await restart("timeout");
          return TIMED_OUT;
        } finally { clearTimeout(timer2); }
      };

      const runUserCode = async (source, filename = "main.py", opts = {}) => {
        const limit = opts.timeoutMs ?? defaultTimeout;
        try {
          const r = await withLimit(limit, () => call("runUserCode", source, filename));
          if (r !== TIMED_OUT) return r;
          return { ok: false, stdout: "", stderr: `TimeoutError: ${filename} ran longer than ${limit / 1000} s and was stopped.\n`, timedOut: true };
        } catch (e) {
          if (e.name === "PythonStopped") return { ok: false, stdout: "", stderr: "KeyboardInterrupt: the run was stopped.\n", stopped: true };
          throw e;
        }
      };
      const callPython = async (name, ...args) => {
        const r = await withLimit(callTimeoutMs, () => call("callPython", name, ...args));
        if (r === TIMED_OUT) throw Object.assign(new Error(`${name} ran longer than ${callTimeoutMs / 1000} s and was stopped`), { name: "TimeoutError" });
        return r;
      };

      rt = {
        ...common, mode: "worker", pyodide: undefined,
        runPython: (code, opts) => { remember("runPython", [code, opts]); return afterRestart(() => call("runPython", code, opts)); },
        runPythonAsync: (code, opts) => { remember("runPythonAsync", [code, opts]); return afterRestart(() => call("runPythonAsync", code, opts)); },
        /** Resolves when the file is written. The last content per path is replayed if the worker is rebuilt. */
        writeFile: (path, text) => { remember("writeFile", [path, text], "file:" + path); return afterRestart(() => call("writeFile", path, text)); },
        readFile: path => afterRestart(() => call("readFile", path)),
        /** Resolves to {ok, stdout, stderr}. On a time limit or interrupt() it resolves {ok:false, timedOut:true} or {ok:false, stopped:true}. */
        runUserCode,
        callPython,
        simLog: () => afterRestart(() => call("simLog")),
        simReset: () => afterRestart(() => call("simReset")),
        /** Stop whatever Python is doing: the worker is terminated and rebuilt from the cached files (a few seconds).
         *  Setup done with writeFile/runPython/runPythonAsync is replayed; variables made by learner code are lost.
         *  Real interrupts need SharedArrayBuffer, which needs cross-origin isolation. GitHub Pages cannot send those headers. */
        interrupt: () => restart("interrupt").then(() => true),
        destroy: () => { if (worker) worker.terminate(); worker = null; dropPending(); },
      };
      /** Compatibility with pages written for the page thread: rt.pyodide.globals.get("fn") returns a function that now returns a Promise. */
      rt.pyodide = { globals: { get: name => (...args) => rt.callPython(name, ...args) } };
    }

    stop(); pct = 100; onProgress({ stage: "ready", step: steps.length, steps: steps.length, percent: 100, text: "Ready" });
    if (offline) setTimeout(rememberPage, 0);
    return rt;
  } catch (e) {
    stop();
    throw e;
  }
}
