/* py-worker.js: runs Pyodide in a module Web Worker. Started by pyodide-boot.js (option worker: true).
 * Messages from the page: {id, op, args}. Replies: {id, ok:true, value} or {id, ok:false, error}.
 * Messages to the page without an id: {type: "step"|"stdout"|"stderr"|"sim", ...}.
 */
import { initRuntime } from "./py-core.js";

let rt = null;
const send = m => self.postMessage(m);

/* Python results can be proxies or other values the structured clone cannot copy. Convert, or fall back to text. */
function plain(v) {
  if (v && typeof v === "object" && typeof v.toJs === "function") {
    try { return v.toJs(); } catch { return String(v); } finally { v.destroy && v.destroy(); }
  }
  if (typeof v === "function") return undefined;
  return v;
}

const ops = {
  async boot(cfg) {
    rt = await initRuntime(cfg, {
      onStep: key => send({ type: "step", key }),
      onStdout: s => send({ type: "stdout", line: s }),
      onStderr: s => send({ type: "stderr", line: s }),
      onSim: json => send({ type: "sim", json }),
    });
  },
  runPython: (code, opts) => plain(rt.runPython(code, opts)),
  runPythonAsync: async (code, opts) => plain(await rt.runPythonAsync(code, opts)),
  writeFile: (path, text) => { rt.writeFile(path, text); },
  readFile: path => rt.readFile(path),
  runUserCode: (src, filename) => rt.runUserCode(src, filename),
  callPython: (name, ...args) => plain(rt.callPython(name, ...args)),
  simLog: () => rt.simLog(),
  simReset: () => { rt.simReset(); },
};

self.onmessage = async ({ data: { id, op, args } }) => {
  try {
    if (!ops[op]) throw new Error("unknown op " + op);
    const value = await ops[op](...(args || []));
    send({ id, ok: true, value });
  } catch (e) {
    send({ id, ok: false, error: { name: e && e.name, message: String((e && e.message) || e), type: e && e.type } });
  }
};
