/* Shared helpers for the runtime tests. Needs puppeteer-core and Chrome:
 *   npm i puppeteer-core     (in the folder you run the tests from)
 *   set CHROME=C:\Program Files\Google\Chrome\Application\chrome.exe   (optional)
 *   python -m http.server 8140   (in the repo root, in another window)    set BASE=http://localhost:8140
 */
import { createRequire } from "node:module";
import path from "node:path";
import { execFileSync } from "node:child_process";
const puppeteer = createRequire(path.join(process.cwd(), "x.js"))("puppeteer-core");

export const BASE = process.env.BASE || "http://localhost:8140";
export const CHROME = process.env.CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";
export const sleep = ms => new Promise(r => setTimeout(r, ms));
export const LOCAL = u => /^(http:\/\/(localhost|127\.0\.0\.1)[:/]|data:|blob:|about:|chrome|devtools)/.test(u);

export async function launch(extra = []) {
  const userDataDir = path.join(process.env.TEMP, "tdlabs", "infra", "profile-" + Date.now() + "-" + Math.random().toString(16).slice(2, 6));
  const browser = await puppeteer.launch({ executablePath: CHROME, headless: true, userDataDir, args: ["--no-sandbox", ...extra] });
  browser.__dir = userDataDir;
  return browser;
}

/* Memory in MB, one PowerShell start per sample: the browser process tree total, and the renderers only (page + workers). */
export function memoryMB(browser) {
  try {
    const ps = `$all=Get-CimInstance Win32_Process; $ids=@(${browser.process().pid}); do { $n=$all | ? { $ids -contains $_.ParentProcessId -and $ids -notcontains $_.ProcessId } | % { $_.ProcessId }; $ids+=$n } while ($n); $ren=@($all | ? { $ids -contains $_.ProcessId -and $_.CommandLine -match '--type=renderer' } | % { $_.ProcessId }); $f={ param($l) ($l | % { (Get-Process -Id $_ -ErrorAction SilentlyContinue).PrivateMemorySize64 } | Measure-Object -Sum).Sum }; "$(& $f $ids) $(& $f $ren)"`;
    const [t, r] = execFileSync("pwsh", ["-NoProfile", "-Command", ps], { encoding: "utf8" }).trim().split(" ").map(x => Math.round(+x / 1048576));
    return { total: t, renderer: r };
  } catch { return null; }
}
/* Counts requests and bytes (encoded size on the wire when the server compresses, else body size) per page. */
export async function trackNetwork(page) {
  const cdp = await page.createCDPSession();
  await cdp.send("Network.enable");
  const stat = { requests: 0, bytes: 0, hosts: new Set(), failed: [], fromSW: 0 };
  const sizes = new Map();
  cdp.on("Network.requestWillBeSent", e => { stat.requests++; try { stat.hosts.add(new URL(e.request.url).host); } catch {} });
  cdp.on("Network.responseReceived", e => { if (e.response.fromServiceWorker) stat.fromSW++; });
  cdp.on("Network.loadingFinished", e => { stat.bytes += e.encodedDataLength || 0; });
  cdp.on("Network.loadingFailed", e => stat.failed.push(e.errorText + " " + (e.blockedReason || "")));
  return { stat, cdp };
}

/* Throttle presets used for the measurements in shared/RUNTIME.md (CDP Network.emulateNetworkConditions, bytes per second).
 * Fast 4G: 9 Mbit/s down, 1.5 Mbit/s up, 170 ms latency.  Slow 4G: 1.6 Mbit/s down, 0.75 Mbit/s up, 150 ms latency (Lighthouse "Slow 4G"). */
export const NET = {
  none: null,
  fast4g: { offline: false, latency: 170, downloadThroughput: 9e6 / 8, uploadThroughput: 1.5e6 / 8 },
  slow4g: { offline: false, latency: 150, downloadThroughput: 1.6e6 / 8, uploadThroughput: 0.75e6 / 8 },
};



