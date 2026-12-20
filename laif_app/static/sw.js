/* LAIF Community — the installed app's service worker.

   Served at /sw.js so it looks after the whole site. It keeps one thing: a
   small "you are offline" page. Every page is still fetched fresh from the
   server, so members always see today's devotional and the latest news; the
   saved page only appears when there is no connection at all. Sign-ins,
   forms, uploads and downloads pass straight through untouched. */

const CACHE = "laif-offline-v1";  // change the name to replace the saved files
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

/* The morning devotional notification (laif_app/push.py sends it). */
self.addEventListener("push", (event) => {
  let message = {};
  try { message = event.data ? event.data.json() : {}; } catch (e) { message = { body: event.data && event.data.text() }; }
  const title = message.title || "LAIF Community";
  event.waitUntil(self.registration.showNotification(title, {
    body: message.body || "Today's devotional is ready.",
    icon: "/static/icons/icon-192.png",
    badge: "/static/icons/badge-96.png",
    tag: message.tag || "laif",
    data: { url: message.url || "/devotional" },
  }));
});

/* A tap opens the devotional: in the app's window if it is open, else a new one. */
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL((event.notification.data && event.notification.data.url) || "/devotional", self.location.origin).href;
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    for (const client of windows) {
      if (new URL(client.url).origin === self.location.origin && "focus" in client) {
        await client.focus();
        if ("navigate" in client) return client.navigate(target);
        return;
      }
    }
    return self.clients.openWindow(target);
  })());
});
