// Cache only the static shell. Session data and protocol cards require the API.
const CACHE = 'secours-shell-v12.1';
const SHELL = [
  '/', '/style.css', '/app.js', '/api.js', '/components.js', '/useSession.js',
  '/location.js', '/bilan.js', '/i18n.js', '/capture.js', '/voice.js',
  '/audio-manifest.js', '/playback.js', '/speech.js',
  '/kit.svg', '/icon.svg', '/manifest.webmanifest', '/icon-192.png', '/icon-512.png',
  '/vendor/react.production.min.js', '/vendor/react-dom.production.min.js',
];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(
    keys.filter(key => key.startsWith('secours-shell-') && key !== CACHE)
      .map(key => caches.delete(key))
  )).then(() => self.clients.claim()));
});

self.addEventListener('fetch', event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin || url.search) return;
  if (SHELL.includes(url.pathname)) {
    event.respondWith(fetch(request).catch(() => caches.match(request)));
  }
});
