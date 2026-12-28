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

/* The daily devotional notification (laif_app/push.py sends it). It arrives at
   midnight, so where the device allows it stays on the screen until it is
   tapped or closed (message.stay) rather than fading while nobody is there. */
self.addEventListener("push", (event) => {
  let message = {};
  try { message = event.data ? event.data.json() : {}; } catch (e) { message = { body: event.data && event.data.text() }; }
  const title = message.title || "LAIF Community";
  event.waitUntil(self.registration.showNotification(title, {
    body: message.body || "Today's devotional is ready.",
    icon: "/static/icons/icon-192.png",
    badge: "/static/icons/badge-96.png",
    tag: message.tag || "laif",
    renotify: true,
    requireInteraction: message.stay === true,
    data: { url: message.url || "/devotional" },
  }));
});

/* Now and then a browser replaces a device's push address by itself. Without
   this the site would keep writing to the old one and the member would hear
   nothing more, so the new address is sent in straight away. */
self.addEventListener("pushsubscriptionchange", (event) => {
  event.waitUntil((async () => {
    let subscription = event.newSubscription;
    if (!subscription) {
      const { publicKey } = await (await fetch("/push/key")).json();
      const padded = (publicKey + "=".repeat((4 - (publicKey.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
      subscription = await self.registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: Uint8Array.from(atob(padded), (c) => c.charCodeAt(0)),
      });
    }
    let timezone = "";
    try { timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) { /* the offset is enough */ }
    await fetch("/push/subscribe", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...subscription.toJSON(), timezone, offset: -new Date().getTimezoneOffset(), welcome: false }),
    });
  })());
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
