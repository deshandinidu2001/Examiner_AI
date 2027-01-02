const VERSION = "examiner-revision-v1";
const ASSETS = ["/revision/index.html", "/revision/offline.js", "/revision/store.js", "/revision/offline.css"];

self.addEventListener("install", event => {
  event.waitUntil(caches.open(VERSION).then(cache => cache.addAll(ASSETS)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key.startsWith("examiner-revision-")
    && key !== VERSION).map(key => caches.delete(key)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin || !ASSETS.includes(url.pathname)) return;
  event.respondWith(caches.open(VERSION).then(cache => cache.match(url.pathname)).then(hit => hit ?? fetch(event.request)));
});
