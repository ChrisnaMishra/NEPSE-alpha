const CACHE_NAME = "nepse-alpha-shell-v2";
// The API adds "Vary: Origin", and the page asks for its script with other headers than this worker
// did, so without this the saved copy is not found.
const ANY = { ignoreVary: true };
const APP_SHELL = ["/", "/index.html", "/manifest.webmanifest", "/icon.svg"];

// The page is useless without its script and styles. They load before this worker controls the
// page, so read their (hashed) names from the page itself and save them on the first visit.
async function saveShell() {
  const cache = await caches.open(CACHE_NAME);
  const page = await fetch("/index.html", { cache: "no-cache" });
  if (!page.ok) throw new Error(`App shell not available: ${page.status}`);
  const html = await page.clone().text();
  const assets = [...html.matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g)].map((match) => match[1]);
  await cache.addAll([...APP_SHELL.filter((path) => path !== "/index.html"), ...assets]);
  await cache.put("/index.html", page);
}

self.addEventListener("install", (event) => {
  event.waitUntil(saveShell());
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
    ))
  );
  self.clients.claim();
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = event.notification.data?.url || "/";
  event.waitUntil(self.clients.matchAll({ type: "window" }).then(async (windows) => {
    if (!windows.length) return self.clients.openWindow(url);
    await windows[0].focus();
    return windows[0].navigate(url);
  }));
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;

  if (request.mode === "navigate") {
    event.respondWith(fetch(request).then((response) => {
      if (response.ok) {
        const copy = response.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put("/index.html", copy));
      }
      return response;
    }).catch(async () => (await caches.match("/index.html", ANY)) || (await caches.match("/", ANY))));
    return;
  }

  if (url.pathname.startsWith("/assets/") || APP_SHELL.includes(url.pathname)) {
    event.respondWith(caches.match(request, ANY).then((cached) => cached || fetch(request).then((response) => {
      if (response.ok) {
        const copy = response.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
      }
      return response;
    })));
  }
});
