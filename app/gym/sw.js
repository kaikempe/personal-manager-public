// Offline shell. The page itself is network-first (3 s, then the cached copy), so a deploy shows on the next open;
// it was cache-first until 2026-12-01 and a new version only appeared on the second open. Other files: cache-first.
const CACHE = "gym-v29";
const FILES = ["./", "index.html", "gymkit.js", "manifest.webmanifest", "icon.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  if (new URL(e.request.url).pathname.startsWith("/api/food")) return;   // the food log must never come from cache
  if (e.request.mode === "navigate") {
    const net = fetch(e.request).then(r => { if (r.ok) { const c = r.clone(); caches.open(CACHE).then(k => k.put(e.request, c)); } return r; });
    const cached = () => caches.match(e.request).then(h => h || caches.match("./"));
    e.respondWith(Promise.race([net, new Promise(ok => setTimeout(ok, 3000))])
      .then(r => r || cached().then(h => h || net))
      .catch(() => cached()));
    return;
  }
  e.respondWith(caches.match(e.request).then(hit => {
    const net = fetch(e.request).then(r => {
      if (r.ok) caches.open(CACHE).then(c => c.put(e.request, r.clone()));
      return r;
    }).catch(() => hit);
    return hit || net;
  }));
});
