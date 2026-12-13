/* Measures first visit, repeat visit and offline repeat visit of one target.
 *   node <repo>/tools/test/measure.mjs --target lab:messages-api|boot:anthropic|boot:fastmcp [--net none|fast4g|slow4g] [--cpu 1|4] [--port 8141] [--worker]
 * Run from a folder with puppeteer-core. Start the server first: node tools/test/serve.mjs 8141 --gzip  (or 8140 without --gzip).
 * Prints one JSON line. Bytes come from the server (what was actually sent), memory from the OS (private bytes of the browser process tree).
 */
import { launch, sleep, NET, memoryMB } from "./lib.mjs";
const arg = (n, d) => { const i = process.argv.indexOf("--" + n); return i < 0 ? d : (process.argv[i + 1] && !process.argv[i + 1].startsWith("--") ? process.argv[i + 1] : true); };
const target = arg("target", "lab:messages-api"), net = arg("net", "none"), cpu = +arg("cpu", 1), port = arg("port", 8141), worker = !!arg("worker", false);
const BASE = `http://localhost:${port}`;
const [kind, name] = target.split(":");
const url = kind === "lab" ? `${BASE}/${name}/index.html` : `${BASE}/tools/test/boot.html`;
const opts = name === "fastmcp" ? { sdk: false, sim: false, packages: ["fastmcp==4.2.9"], worker } : { worker };
const stats = async reset => { const r = await fetch(`${BASE}/__stats${reset ? "/reset" : ""}`); return reset ? null : r.json(); };

const b = await launch();
const res = { target, net, cpu, port, worker, gzip: port == 8141 };
async function visit(label, { offline = false } = {}) {
  const page = await b.newPage();
  const cdp = await page.createCDPSession();
  if (cpu > 1) await cdp.send("Emulation.setCPUThrottlingRate", { rate: cpu });
  if (NET[net]) await cdp.send("Network.emulateNetworkConditions", NET[net]);
  if (offline) await page.setOfflineMode(true);
  await stats(true);
  let peak = { total: 0, renderer: 0 }; let sampling = true;
  const sampler = (async () => { while (sampling) { const s = memoryMB(b); if (s) { peak.total = Math.max(peak.total, s.total); peak.renderer = Math.max(peak.renderer, s.renderer); } await sleep(5000); } })();
  const t0 = Date.now();
  await page.goto(url, { waitUntil: "domcontentloaded", timeout: 600000 });
  if (kind === "lab") await page.waitForFunction(() => window.__lab && window.__lab.state.ready, { timeout: 900000, polling: 250 });
  else { await page.waitForFunction(() => window.__ready); await page.evaluate(o => window.__boot(o), opts); }
  const ms = Date.now() - t0;
  const s = await stats(false);
  sampling = false; await sampler;
  const idle = memoryMB(b) || {};
  res[label] = { readyMs: ms, requests: s.requests, MB: +(s.bytes / 1048576).toFixed(2), peakTotalMB: peak.total, peakRendererMB: peak.renderer, idleTotalMB: idle.total, idleRendererMB: idle.renderer };
  await sleep(4000);      // let the service worker finish remembering the page's files
  await page.close();
}
try {
  await visit("first");
  await visit("repeat");
  await visit("offline", { offline: true });
} catch (e) { res.error = String(e.message || e); }
await b.close();
console.log(JSON.stringify(res));

