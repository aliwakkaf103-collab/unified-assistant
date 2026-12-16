/* Assistant service worker: app-shell caching for instant / offline-ish load.
 *
 * Caching contract (keep auth safe):
 * - Only GET requests are ever cached. POST/PUT/PATCH/DELETE always go to
 *   the network and are never stored.
 * - /api/** is network-first and NEVER cached for auth endpoints
 *   (/api/v1/auth/*, login, refresh, logout). Other API GETs fall back to
 *   cache only as a last resort and are not written back, so tokens and
 *   tenant data never persist in the Cache Storage of a shared device.
 * - The HTML document (navigations, /, /index.html) is NETWORK-FIRST: a stale
 *   document is what kept phones on an old build for several reloads (the owner's
 *   report, 2026-12-05). The cache is only an offline fallback.
 * - Hashed static assets (/assets/*, /icons/*, fonts, manifest) stay
 *   cache-first: their names change with every build, so they cannot go stale.
 */
const CACHE_VERSION = "a30-shell-v2";
const SHELL_CACHE = `${CACHE_VERSION}:shell`;

const NEVER_CACHE_PATH = /^\/api\//;

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(SHELL_CACHE)
      .then((cache) => cache.addAll(["/manifest.webmanifest", "/icons/icon-192.png"]))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => !k.startsWith(CACHE_VERSION)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

function isDocument(url, request) {
  if (url.origin !== self.location.origin) return false;
  return request.mode === "navigate" || url.pathname === "/" || url.pathname === "/index.html";
}

function isStaticAsset(url) {
  if (url.origin !== self.location.origin) return false;
  if (NEVER_CACHE_PATH.test(url.pathname)) return false;
  return (
    url.pathname.startsWith("/assets/") ||
    url.pathname.startsWith("/icons/") ||
    url.pathname === "/manifest.webmanifest" ||
    /\.(?:js|css|png|svg|woff2?|ttf|otf)$/.test(url.pathname)
  );
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return; // never intercept mutations

  const url = new URL(request.url);

  // API traffic: straight to the network, never stored. Navigation-style
  // failures simply propagate so the app can show its own error state.
  if (NEVER_CACHE_PATH.test(url.pathname)) return;

  // The document itself: network-first, cache only as the offline fallback.
  // This is the fix for "new deploys do not appear on my phone".
  if (isDocument(url, request)) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok && response.type === "basic") {
            const clone = response.clone();
            caches.open(SHELL_CACHE).then((cache) => cache.put("/index.html", clone));
          }
          return response;
        })
        .catch(() =>
          caches
            .match("/index.html")
            .then((cached) => cached || caches.match("/"))
            // Nothing cached either: a network error the browser shows as offline, not a TypeError from respondWith(undefined).
            .then((cached) => cached || Response.error()),
        ),
    );
    return;
  }

  if (!isStaticAsset(url)) return;

  // Hashed static shell: cache-first with a background revalidate.
  event.respondWith(
    caches.match(request).then((cached) => {
      const network = fetch(request)
        .then((response) => {
          if (response.ok && response.type === "basic") {
            const clone = response.clone();
            caches.open(SHELL_CACHE).then((cache) => cache.put(request, clone));
          }
          return response;
        })
        .catch(() => cached || Response.error());
      return cached || network;
    }),
  );
});
