/* Ballistic Lab — Service Worker v1.4 */
const CACHE = 'ballistic-lab-v1.4';
// Never cache HTML — only cache stable versioned static assets
const PRECACHE = ['/static/app.js?v=5', '/static/style.css'];

self.addEventListener('install', e => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(PRECACHE)));
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  const url = new URL(e.request.url);
  // Always fetch fresh: HTML pages, API calls, cross-origin
  if (e.request.mode === 'navigate') return;
  if (url.pathname === '/' || url.pathname.endsWith('.html')) return;
  if (url.pathname.startsWith('/api/')) return;
  if (url.origin !== location.origin) return;

  e.respondWith(
    caches.match(e.request).then(cached => {
      const network = fetch(e.request).then(res => {
        caches.open(CACHE).then(c => c.put(e.request, res.clone()));
        return res;
      });
      return cached || network;
    })
  );
});
