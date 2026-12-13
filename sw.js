/* sw.js: makes the labs load fast on repeat visits and work offline. Scope: the whole site.
 *
 *   shared/vendor/**  cache-first. These files never change under the same VENDOR_ID (tools/vendor.mjs rewrites VENDOR_ID).
 *   everything else   network-first with a 3.5 s wait, then the cached copy. HTML changes show up as soon as the network answers.
 *   other hosts       never touched. The labs load nothing from another host.
 *
 * To roll out a change to this file or to force every shell cache to reset, change SHELL_VERSION.
 * The page tells this worker which files it loaded ({type:"cache-urls"}), so the page itself also works offline.
 */
const SHELL_VERSION = "2";
const VENDOR_ID = "533a97d7d080"; // set by tools/vendor.mjs
const SHELL = `labs-shell-${SHELL_VERSION}`;
const VENDOR = `labs-vendor-${VENDOR_ID}`;
const VENDOR_PATH = new URL("./shared/vendor/", self.registration.scope).pathname;
const SELF_PATH = new URL("./sw.js", self.registration.scope).pathname;
const WAIT_MS = 3500;

self.addEventListener("install", e => e.waitUntil(self.skipWaiting()));
self.addEventListener("activate", e => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith("labs-") && ![SHELL, VENDOR].includes(k)) await caches.delete(k);
  await self.clients.claim();
})()));

const wait = ms => new Promise(r => setTimeout(r, ms));
const keep = async (cacheName, req, res) => { if (res && (res.ok || res.type === "opaque")) await (await caches.open(cacheName)).put(req, res.clone()); };

async function cacheFirst(req, cacheName) {
  const cache = await caches.open(cacheName);
  const hit = await cache.match(req);
  if (hit) return hit;
  const res = await fetch(req);
  if (res.ok || res.type === "opaque") cache.put(req, res.clone());
  return res;
}

async function networkFirst(event, req) {
  const cache = await caches.open(SHELL);
  const nav = req.mode === "navigate";
  const hit = await cache.match(req, { ignoreSearch: nav });
  const net = (nav ? fetch(req.url, { cache: "no-cache", credentials: "same-origin" }) : fetch(req, { cache: "no-cache" }))
    .then(res => { if (res.ok) event.waitUntil(keep(SHELL, nav ? new Request(req.url) : req, res)); return res; });
  if (!hit) return net;
  return Promise.race([net.catch(() => hit), wait(WAIT_MS).then(() => hit)]);
}

self.addEventListener("fetch", event => {
  const req = event.request;
  if (req.method !== "GET" || req.headers.has("range")) return;
  const url = new URL(req.url);
  if (url.origin === self.location.origin) {
    if (url.pathname === SELF_PATH) return;
    event.respondWith(url.pathname.startsWith(VENDOR_PATH) ? cacheFirst(req, VENDOR) : networkFirst(event, req));
  }
});

self.addEventListener("message", event => {
  const d = event.data;
  if (!d || d.type !== "cache-urls" || !Array.isArray(d.urls)) return;
  event.waitUntil((async () => {
    for (const u of new Set(d.urls)) {
      let url; try { url = new URL(u); } catch { continue; }
      if (url.origin !== self.location.origin || url.pathname === SELF_PATH) continue;
      const name = url.pathname.startsWith(VENDOR_PATH) ? VENDOR : SHELL;
      const cache = await caches.open(name);
      if (await cache.match(url.href, { ignoreSearch: name === SHELL })) continue;
      try { const res = await fetch(url.href); if (res.ok) await cache.put(url.href, res); } catch { /* offline now: skip */ }
    }
  })());
});
