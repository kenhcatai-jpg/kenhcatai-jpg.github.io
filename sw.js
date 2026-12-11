const CACHE_VERSION = "mwn-pwa-v14";
const API_CACHE = "mwn-nws-api-v1";
const IMG_CACHE = "mwn-img-v1";

const PRECACHE_URLS = [
  "/",
  "/alerts.html",
  "/styles.css",
  "/analytics.js",
  "/promo.js",
  "/newsletter.js",
  "/pwa.js",
  "/pwa.js?v=4",
  "/manifest.webmanifest",
  "/brand/icon-192.png",
  "/brand/icon-512.png",
  "/brand/apple-touch-icon.png",
  "/data/gear.json",
  "/data/newsletter_config.json",
  "/data/home_feed.json",
  "/data/slugs.json"
];

const NETWORK_FIRST_PATHS = new Set([
  "/alerts.html",
  "/data/home_feed.json",
  "/data/news.json",
  "/data/gear.json",
  "/data/newsletter_config.json",
  "/data/slugs.json"
]);

const SWR_PATHS = new Set([
  "/styles.css",
  "/app.js",
  "/analytics.js",
  "/promo.js",
  "/newsletter.js",
  "/pwa.js",
  "/manifest.webmanifest",
  "/brand/icon-192.png",
  "/brand/icon-512.png",
  "/brand/apple-touch-icon.png"
]);

const BYPASS_HOSTS = [
  "google-analytics.com",
  "googletagmanager.com",
  "goatcounter.com",
  "gc.zgo.at",
  "formsubmit.co",
  "script.google.com",
  "googleusercontent.com",
  "faves.grow.me",
  "subscribe-forms.beehiiv.com"
];

function isCacheableExternalApi(url) {
  const host = url.hostname.toLowerCase();
  return (
    (host === "api.weather.gov" && url.pathname.startsWith("/alerts/active")) ||
    (host === "api.zippopotam.us" && url.pathname.startsWith("/us/"))
  );
}

function shouldBypass(url) {
  const host = url.hostname.toLowerCase();
  if (BYPASS_HOSTS.some((h) => host === h || host.endsWith("." + h))) return true;
  if (url.origin !== self.location.origin) {
    return !isCacheableExternalApi(url);
  }
  return false;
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
          .filter((k) => k !== CACHE_VERSION && k !== API_CACHE && k !== IMG_CACHE)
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

  // Network-first with offline cache fallback for NWS Alerts & Zippopotam.us
  if (isCacheableExternalApi(url)) {
    event.respondWith(
      fetch(event.request)
        .then((res) => {
          if (res && res.ok) {
            const copy = res.clone();
            caches.open(API_CACHE).then((c) => c.put(event.request.url, copy)).catch(() => {});
          }
          return res;
        })
        .catch(async () => {
          const cached = await caches.match(event.request.url);
          if (cached) return cached;
          return new Response(JSON.stringify({ offline: true, features: [] }), {
            status: 503,
            headers: { "Content-Type": "application/json" }
          });
        })
    );
    return;
  }

  const path = url.pathname;

  if (path.startsWith("/assets/images/") || path.startsWith("/assets/gear/")) {
    event.respondWith(
      caches.open(IMG_CACHE).then(async (cache) => {
        const cached = await cache.match(event.request);
        if (cached) return cached;
        const res = await fetch(event.request);
        if (res && res.ok) {
          cache.put(event.request, res.clone()).catch(() => {});
        }
        return res;
      })
    );
    return;
  }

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
          const cached =
            (await caches.match(cacheKey)) ||
            (await caches.match(event.request)) ||
            (path.startsWith("/alerts") ? await caches.match("/alerts.html") : await caches.match("/"));
          if (cached) return cached;
          return new Response("Offline — open /alerts.html to use the 72-hour offline calculator.", {
            status: 503,
            statusText: "Offline",
            headers: { "Content-Type": "text/plain; charset=utf-8" }
          });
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
        const cached = (await cache.match(event.request)) || (await cache.match(path));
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
