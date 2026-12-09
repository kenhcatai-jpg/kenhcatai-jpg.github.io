const CACHE_VERSION = "mwn-pwa-v10";
const PRECACHE_URLS = [
  "/",
  "/alerts.html",
  "/styles.css",
  "/pwa.js",
  "/manifest.webmanifest",
  "/brand/icon-192.png",
  "/brand/icon-512.png",
  "/brand/apple-touch-icon.png",
  "/data/gear.json",
  "/data/news.json",
  "/data/slugs.json"
];

const NETWORK_FIRST_PATHS = new Set([
  "/alerts.html",
  "/data/news.json",
  "/data/gear.json",
  "/data/slugs.json"
]);

const SWR_PATHS = new Set([
  "/styles.css",
  "/app.js",
  "/pwa.js",
  "/manifest.webmanifest",
  "/brand/icon-192.png",
  "/brand/icon-512.png",
  "/brand/apple-touch-icon.png"
]);

const BYPASS_HOSTS = [
  "api.weather.gov",
  "google-analytics.com",
  "googletagmanager.com",
  "goatcounter.com",
  "gc.zgo.at",
  "formsubmit.co",
  "script.google.com",
  "googleusercontent.com"
];

function shouldBypass(url) {
  if (url.origin !== self.location.origin) return true;
  const host = url.hostname.toLowerCase();
  return BYPASS_HOSTS.some((h) => host === h || host.endsWith("." + h));
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_VERSION).then(async (cache) => {
      await Promise.allSettled(
        PRECACHE_URLS.map(async (u) => {
          try {
            const res = await fetch(new Request(u, { cache: "reload" }));
            if (res && res.ok) {
              await cache.put(u, res);
            }
          } catch (_) {}
        })
      );
    }).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k !== CACHE_VERSION)
          .map((k) => caches.delete(k))
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;

  let url;
  try {
    url = new URL(event.request.url);
  } catch (_) {
    return;
  }

  if (shouldBypass(url)) return;

  const path = url.pathname;

  if (event.request.mode === "navigate") {
    const cacheKey = path === "/index.html" ? "/" : path;
    event.respondWith(
      fetch(event.request)
        .then((res) => {
          if (res && res.ok) {
            const copy = res.clone();
            caches.open(CACHE_VERSION).then((c) => c.put(cacheKey, copy)).catch(() => {});
          }
          return res;
        })
        .catch(async () => {
          const cached = (await caches.match(cacheKey)) || (await caches.match(event.request));
          if (cached) return cached;
          return new Response("Offline", { status: 503, statusText: "Offline" });
        })
    );
    return;
  }

  if (NETWORK_FIRST_PATHS.has(path)) {
    event.respondWith(
      fetch(event.request)
        .then((res) => {
          if (res && res.ok) {
            const copy = res.clone();
            caches.open(CACHE_VERSION).then((c) => c.put(path, copy)).catch(() => {});
          }
          return res;
        })
        .catch(async () => {
          const cached = await caches.match(path);
          if (cached) return cached;
          throw new Error("Offline and not cached: " + path);
        })
    );
    return;
  }

  if (SWR_PATHS.has(path)) {
    event.respondWith(
      caches.open(CACHE_VERSION).then(async (cache) => {
        const cached = await cache.match(path);
        const fetchPromise = fetch(event.request)
          .then((res) => {
            if (res && res.ok) {
              cache.put(path, res.clone()).catch(() => {});
            }
            return res;
          })
          .catch(() => null);
        return cached || (await fetchPromise);
      })
    );
  }
});
