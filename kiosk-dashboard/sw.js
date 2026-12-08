/**
 * Service Worker for Kiosk Dashboard V5 PWA
 * Strategy: Network-only for live APIs (Firebase + Google Sheets),
 * Network-first for app shell so updates always appear immediately.
 */

const CACHE_NAME = 'kiosk-dashboard-v11';
const STATIC_CACHE = 'kiosk-static-v11';

self.addEventListener('install', (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((cacheNames) =>
      Promise.all(
        cacheNames
          .filter((name) => name !== CACHE_NAME && name !== STATIC_CACHE)
          .map((name) => caches.delete(name))
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET') return;

  // Never cache live APIs or SSE streams
  if (
    url.hostname.includes('firebasedatabase.app') ||
    url.hostname.includes('docs.google.com') ||
    url.hostname.includes('script.google.com') ||
    url.hostname.includes('sheets.googleapis.com')
  ) {
    return;
  }

  // Network-first for app files so every GitHub Pages update loads immediately
  event.respondWith(
    fetch(event.request)
      .then((response) => {
        if (response && response.status === 200) {
          const clone = response.clone();
          caches.open(STATIC_CACHE).then((cache) => cache.put(event.request, clone));
        }
        return response;
      })
      .catch(() => caches.match(event.request))
  );
});
