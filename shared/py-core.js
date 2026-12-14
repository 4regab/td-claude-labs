/* py-core.js: starts Pyodide from the vendored files and builds the runtime functions.
 * Used by pyodide-boot.js (main-thread mode) and by py-worker.js (Web Worker mode). Labs do not import this file.
 * Everything here is synchronous Python access; the worker wraps it in messages.
 */
export const PYODIDE_VERSION = "0.29.3";
export const ANTHROPIC_VERSION = "2.20.0";
const SIM_FILES = ["__init__.py", "core.py", "validate.py", "cache.py", "batches.py"];
const SIM_DIR = "/home/pyodide/_shared";

const sleep = ms => new Promise(r => setTimeout(r, ms));
async function retry(label, fn, tries = 3) {
  let last;
  for (let i = 0; i < tries; i++) {
    try { return await fn(i); } catch (e) { last = e; if (i < tries - 1) await sleep(600 * (i + 1)); }
  }
  throw new Error(`${label}: ${String((last && last.message) || last).split("\n").slice(-1)[0]}`);
}

/* Browsers have no threads or Unix-only modules. FastMCP imports these, so give it harmless stand-ins. */
const STUBS = {
  watchfiles: "def watch(*a, **k):\n    raise RuntimeError('not available in the browser')\nasync def awatch(*a, **k):\n    raise RuntimeError('not available in the browser')\n",
  fcntl: "",
};

const canon = n => n.toLowerCase().replace(/[-_.]+/g, "-");
const parseReq = r => { const m = /^\s*([A-Za-z0-9_.-]+)\s*(?:==\s*([^\s;]+))?\s*$/.exec(r); return m ? { name: m[1], version: m[2] || null } : null; };

/**
 * @param {object} cfg  plain data (it is sent to the worker): {indexURL, simBase, sdk, sim, packages, pyodidePackages, micropip, stubs}
 * @param {object} hooks {onStep(key), onStdout(line), onStderr(line), onSim(json)}
 */
export async function initRuntime(cfg, hooks) {
  const { indexURL, simBase, sdk, sim, packages, pyodidePackages } = cfg;
  const stubs = cfg.stubs || (packages.some(p => canon(parseReq(p)?.name || "") === "fastmcp") ? ["watchfiles", "fcntl"] : []);

  /* 1. Pyodide runtime, from our own origin */
  hooks.onStep("py");
  const py = await retry(`Could not load the Python runtime from ${new URL(indexURL).host}`, async () => {
    const { loadPyodide } = await import(/* @vite-ignore */ indexURL + "pyodide.module.js");
    return loadPyodide({ indexURL, lockFileURL: indexURL + "pyodide-lock.json", stdout: hooks.onStdout, stderr: hooks.onStderr });
  });

  /* 2. packages: wheels listed in the vendored lock load with loadPackage (no other host is contacted) */
  const wantsPip = sdk || packages.length || pyodidePackages.length || cfg.micropip;
  if (wantsPip) {
    hooks.onStep("pip");
    const lock = (await (await fetch(indexURL + "pyodide-lock.json")).json()).packages;
    const vendored = new Map(Object.entries(lock).map(([k, v]) => [canon(k), v.version]));
    const local = [], remote = [];
    const want = [...(sdk ? [`anthropic==${cfg.anthropicVersion}`] : []), ...packages];
    for (const r of want) {
      const q = parseReq(r);
      if (q && vendored.has(canon(q.name)) && (!q.version || vendored.get(canon(q.name)) === q.version)) local.push(canon(q.name));
      else remote.push(r);
    }
    for (const n of pyodidePackages) {
      if (!vendored.has(canon(n))) throw new Error(`"${n}" is not vendored. Add it to tools/vendor-manifest.json and run tools/vendor.mjs.`);
      local.push(canon(n));
    }
    if (local.length) await retry("Could not load " + local.join(", "), () => py.loadPackage(local));
    if (cfg.micropip || remote.length) {
      await retry("Could not load micropip", () => py.loadPackage("micropip"));
      if (remote.length) {
        console.warn("[pyodide-boot] not vendored, installing from PyPI (needs the network):", remote.join(", "));
        py.globals.set("_boot_reqs", py.toPy(remote));
        await retry("Could not install " + remote.join(", ") + " from pypi.org. Check your internet connection", () =>
          py.runPythonAsync("import micropip\nfor r in _boot_reqs:\n    await micropip.install(r)\ndel _boot_reqs"));
      }
    }
  }
  if (stubs.length) {
    py.globals.set("_boot_stubs", py.toPy(Object.fromEntries(stubs.map(n => [n, STUBS[n] ?? ""]))));
    py.runPython(`
import sys, types
for _n, _src in _boot_stubs.items():
    if _n not in sys.modules:
        _m = types.ModuleType(_n); exec(_src, _m.__dict__); sys.modules[_n] = _m
del _boot_stubs
`);
  }

  /* 3. claude_sim */
  if (sim) {
    hooks.onStep("sim");
    py.FS.mkdirTree(`${SIM_DIR}/claude_sim`);
    for (const f of SIM_FILES) {
      const url = simBase + f;
      const text = await retry(`Could not load claude_sim/${f}`, async () => {
        const r = await fetch(url); if (!r.ok) throw new Error(`HTTP ${r.status} for ${url}`); return r.text();
      });
      py.FS.writeFile(`${SIM_DIR}/claude_sim/${f}`, text);
    }
    py.globals.set("_js_sim_emit", hooks.onSim);
    await py.runPythonAsync(`
import sys, json
sys.path.insert(0, ${JSON.stringify(SIM_DIR)})
import claude_sim
${sdk ? "claude_sim.install()" : ""}
claude_sim.add_listener(lambda e: _js_sim_emit(json.dumps(e)))
`);
  }

  /* user code runner: runs source like `python main.py` and returns what was printed */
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
  const home = p => (p.startsWith("/") ? p : `/home/pyodide/${p}`);

  return {
    py,
    runPython: (code, opts) => py.runPython(code, opts),
    runPythonAsync: (code, opts) => py.runPythonAsync(code, opts),
    writeFile: (path, text) => py.FS.writeFile(home(path), text),
    readFile: path => py.FS.readFile(home(path), { encoding: "utf8" }),
    runUserCode(source, filename = "main.py") {
      const r = runUser(source, filename);
      try { const [stdout, stderr, ok] = r.toJs(); return { ok, stdout, stderr }; } finally { r.destroy && r.destroy(); }
    },
    callPython(name, ...args) { const f = py.globals.get(name); try { const r = f(...args); return r && r.toJs ? r.toJs() : r; } finally { f.destroy && f.destroy(); } },
    simLog: () => JSON.parse(py.runPython("import json, claude_sim\njson.dumps(claude_sim.log)")),
    simReset: () => py.runPython("import claude_sim\nclaude_sim.reset()"),
  };
}

