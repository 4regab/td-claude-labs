// Runs the claude_sim tests inside Pyodide 0.29.3 on Node.
// Usage: PYODIDE_MJS=<path to node_modules/pyodide/pyodide.mjs> node pyodide_run.mjs
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const { loadPyodide } = await import(process.env.PYODIDE_MJS ? pathToFileURL(process.env.PYODIDE_MJS).href : "pyodide");
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");   // shared/claude_sim
const py = await loadPyodide({ stdout: s => console.log(s), stderr: s => console.log(s) });
await py.loadPackage("micropip");

const put = (srcDir, dstDir) => {
  py.FS.mkdirTree(dstDir);
  for (const f of fs.readdirSync(srcDir)) {
    const p = path.join(srcDir, f);
    if (fs.statSync(p).isFile() && /\.py$/.test(f)) py.FS.writeFile(`${dstDir}/${f}`, fs.readFileSync(p, "utf8"));
  }
};
put(root, "/home/pyodide/claude_sim");
put(path.join(root, "tests"), "/home/pyodide/claude_sim/tests");

await py.runPythonAsync(`
import micropip, sys
await micropip.install("anthropic==2.20.0")
sys.path.insert(0, "/home/pyodide")
import platform, anthropic
print("Pyodide Python", platform.python_version(), "| anthropic", anthropic.__version__)
`);
try {
  await py.runPythonAsync(`
exec(open("/home/pyodide/claude_sim/tests/run_tests.py").read(), {"__name__": "__main__", "__file__": "/home/pyodide/claude_sim/tests/run_tests.py"})
`);
  await py.runPythonAsync(`import test_claude_sim; await test_claude_sim.async_smoke()`);
} catch (e) {
  console.log("FAILED:", String(e).split("\n").slice(-4).join("\n"));
  process.exit(1);
}
