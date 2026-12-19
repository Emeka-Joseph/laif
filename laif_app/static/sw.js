/* LAIF Community — the installed app's service worker.

   Served at /sw.js so it looks after the whole site. It keeps one thing: a
   small "you are offline" page. Every page is still fetched fresh from the
   server, so members always see today's devotional and the latest news; the
   saved page only appears when there is no connection at all. Sign-ins,
   forms, uploads and downloads pass straight through untouched. */

const CACHE = "laif-offline-v1";
const OFFLINE_PAGE = "/static/offline.html";
const OFFLINE_FILES = [OFFLINE_PAGE, "/static/icons/icon-192.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(OFFLINE_FILES)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(names.filter((n) => n !== CACHE).map((n) => caches.delete(n))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" || request.mode !== "navigate") return;
  event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_PAGE)));
});
