/* pyodide-boot.js: shared loader for the Claude labs (not used by mcp-server/).
 *
 *   import { bootPyodide } from "../shared/pyodide-boot.js";
 *   const rt = await bootPyodide({ onProgress: p => ..., onStdout: s => ..., onStderr: s => ... });
 *   rt.onSimLog(entry => ...);                       // every simulated API request and response
 *   await rt.runPythonAsync(scenarioSource);         // registers scenarios
 *   const r = await rt.runUserCode(code, "main.py"); // {ok, stdout, stderr}
 *
 * Python 3.13 (Pyodide 0.29.3) with the real `anthropic` SDK and the claude_sim package.
 */
export const PYODIDE_VERSION = "0.29.3";
export const ANTHROPIC_VERSION = "2.20.0";
const CDNS = [
  `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`,
  `https://fastly.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`,
];
const SIM_FILES = ["__init__.py", "core.py", "validate.py"];
const SIM_DIR = "/home/pyodide/_shared";

const sleep = ms => new Promise(r => setTimeout(r, ms));
async function retry(label, fn, tries = 3) {
  let last;
  for (let i = 0; i < tries; i++) {
    try { return await fn(i); } catch (e) { last = e; if (i < tries - 1) await sleep(800 * (i + 1)); }
  }
  throw new Error(`${label}: ${String((last && last.message) || last).split("\n").slice(-1)[0]}`);
}

/* Steps and their share of the progress bar. secs is a rough duration used to creep the bar between real events. */
const STEPS = [
  { key: "py",  text: `Loading Python (Pyodide ${PYODIDE_VERSION})`, from: 0,  to: 40, secs: 6 },
  { key: "pip", text: `Installing the Anthropic SDK ${ANTHROPIC_VERSION}`, from: 40, to: 92, secs: 14 },
  { key: "sim", text: "Starting the Claude simulator", from: 92, to: 100, secs: 2 },
];

/**
 * @param {object} o
 * @param {(p:{stage:string, step:number, steps:number, text:string, percent:number})=>void} [o.onProgress]
 * @param {(line:string)=>void} [o.onStdout]  called per line of Python print() output
 * @param {(line:string)=>void} [o.onStderr]
 * @param {string[]} [o.packages]  extra pinned micropip requirements, e.g. ["pyyaml==6.0.2"]
 * @param {string[]} [o.pyodidePackages]  extra packages from the Pyodide distribution, e.g. ["numpy"]
 * @param {boolean} [o.sdk=true]  install the real anthropic SDK
 * @param {boolean} [o.sim=true]  load claude_sim and call install()
 */
export async function bootPyodide(o = {}) {
  const { onProgress = () => {}, onStdout = () => {}, onStderr = () => {}, packages = [], pyodidePackages = [], sdk = true, sim = true } = o;
  const steps = STEPS.filter(s => (s.key !== "pip" || sdk || packages.length || pyodidePackages.length) && (s.key !== "sim" || sim));
  let pct = 0, timer = null;
  const report = (s, n) => onProgress({ stage: s.key, step: n + 1, steps: steps.length, percent: Math.round(pct),
    text: `Step ${n + 1} of ${steps.length}: ${s.text}, about ${s.secs} s` });
  const begin = n => {                                  // creep the bar toward the end of the step
    const s = steps[n]; clearInterval(timer); pct = s.from; report(s, n);
    const t0 = Date.now();
    timer = setInterval(() => {
      const k = Math.min(1, (Date.now() - t0) / (s.secs * 1000));
      pct = s.from + (s.to - s.from) * 0.95 * (1 - Math.pow(1 - k, 2)); report(s, n);
    }, 250);
  };
  const stop = () => clearInterval(timer);
  const at = key => steps.findIndex(s => s.key === key);

  try {
    /* 1. Pyodide */
    begin(at("py"));
    const py = await retry("Could not load Pyodide from cdn.jsdelivr.net. Check your internet connection", async i => {
      const base = CDNS[i % CDNS.length];
      const { loadPyodide } = await import(/* @vite-ignore */ base + "pyodide.mjs");
      return loadPyodide({ indexURL: base,
        stdout: s => onStdout(s), stderr: s => onStderr(s) });
    });

    /* 2. packages */
    if (at("pip") >= 0) {
      begin(at("pip"));
      await retry("Could not load micropip", () => py.loadPackage("micropip"));
      if (pyodidePackages.length) await retry("Could not load " + pyodidePackages.join(", "), () => py.loadPackage(pyodidePackages));
      const reqs = [...(sdk ? [`anthropic==${ANTHROPIC_VERSION}`] : []), ...packages];
      if (reqs.length) {
        py.globals.set("_boot_reqs", py.toPy(reqs));
        await retry("Could not install " + reqs.join(", ") + " from pypi.org. Check your internet connection", () =>
          py.runPythonAsync("import micropip\nfor r in _boot_reqs:\n    await micropip.install(r)\ndel _boot_reqs"));
      }
    }

    /* 3. claude_sim */
    const listeners = new Set();
    if (at("sim") >= 0) {
      begin(at("sim"));
      py.FS.mkdirTree(`${SIM_DIR}/claude_sim`);
      for (const f of SIM_FILES) {
        const url = new URL(`./claude_sim/${f}`, import.meta.url);
        const res = await retry(`Could not load claude_sim/${f}`, async () => {
          const r = await fetch(url); if (!r.ok) throw new Error(`HTTP ${r.status} for ${url.pathname}`); return r.text();
        });
        py.FS.writeFile(`${SIM_DIR}/claude_sim/${f}`, res);
      }
      const emit = json => {
        const entry = JSON.parse(json);
        listeners.forEach(cb => { try { cb(entry); } catch (e) { console.error(e); } });
        if (typeof globalThis.dispatchEvent === "function" && typeof CustomEvent === "function")
          globalThis.dispatchEvent(new CustomEvent("claude-sim-log", { detail: entry }));
      };
      py.globals.set("_js_sim_emit", emit);
      await py.runPythonAsync(`
import sys, json
sys.path.insert(0, ${JSON.stringify(SIM_DIR)})
import claude_sim
${sdk ? "claude_sim.install()" : ""}
claude_sim.add_listener(lambda e: _js_sim_emit(json.dumps(e)))
`);
    }

    /* user code runner: runs source like \`python main.py\` and returns what was printed */
    await py.runPythonAsync(`
import io, sys, traceback, contextlib, linecache
def _run_user_code(source, filename="main.py"):
    out, err, ok = io.StringIO(), io.StringIO(), True
    g = {"__name__": "__main__", "__file__": filename}
    linecache.cache[filename] = (len(source), None, source.splitlines(True), filename)  # so tracebacks show the code line
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            exec(compile(source, filename, "exec"), g)
        except SystemExit as e:
            ok = e.code in (None, 0)
        except BaseException as e:
            ok = False
            tb = traceback.extract_tb(e.__traceback__)
            keep = [f for f in tb if f.filename == filename]
            print("Traceback (most recent call last):", file=err)
            for line in traceback.format_list(keep): err.write(line)
            err.write("".join(traceback.format_exception_only(type(e), e)))
    globals()["_user_ns"] = g   # the namespace of the last run, for checks: rt.runPython("_user_ns['x']")
    return out.getvalue(), err.getvalue(), ok
`);
    const runUser = py.globals.get("_run_user_code");
    stop(); pct = 100; onProgress({ stage: "ready", step: steps.length, steps: steps.length, percent: 100, text: "Ready" });

    return {
      pyodide: py,
      version: { pyodide: PYODIDE_VERSION, anthropic: sdk ? ANTHROPIC_VERSION : null },
      runPython: (code, opts) => py.runPython(code, opts),
      runPythonAsync: (code, opts) => py.runPythonAsync(code, opts),
      /** Write a file into the learner's home folder (the working directory of runUserCode). */
      writeFile: (path, text) => py.FS.writeFile(path.startsWith("/") ? path : `/home/pyodide/${path}`, text),
      readFile: path => py.FS.readFile(path.startsWith("/") ? path : `/home/pyodide/${path}`, { encoding: "utf8" }),
      /** Run source as `python <filename>`. Returns {ok, stdout, stderr}. Never throws for errors in the learner's code.
       *  Afterwards the file's variables are in the Python dict `_user_ns` (use runPython to read them in checks). */
      runUserCode(source, filename = "main.py") {
        const [stdout, stderr, ok] = runUser(source, filename).toJs();
        return { ok, stdout, stderr };
      },
      /** Call a function you defined in Python with runPythonAsync and return its value as a JS value. */
      callPython: (name, ...args) => { const f = py.globals.get(name); try { const r = f(...args); return r && r.toJs ? r.toJs() : r; } finally { f.destroy && f.destroy(); } },
      /** Subscribe to simulated API traffic. Entry: {n,time,method,path,status,ok,duration_ms,request,response}. Returns an unsubscribe function. */
      onSimLog(cb) { listeners.add(cb); return () => listeners.delete(cb); },
      /** The simulator's whole log so far as an array of entries. */
      simLog: () => JSON.parse(py.runPython("import json, claude_sim\njson.dumps(claude_sim.log)")),
      /** Clear the log and the id counters (scenarios stay). */
      simReset: () => py.runPython("import claude_sim\nclaude_sim.reset()"),
    };
  } catch (e) {
    stop();
    throw e;
  }
}
