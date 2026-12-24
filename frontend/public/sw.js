/* eslint-disable no-restricted-globals */
/**
 * Service worker Study AI.
 *
 * Задача скромная и безопасная: приложение открывается даже при плохой сети,
 * а оболочка (HTML/иконки/собранные бандлы) берётся из кеша.
 * Запросы к API (/api/…) НИКОГДА не кешируются — иначе можно показать
 * пользователю чужие или устаревшие данные.
 */
const CACHE = 'study-ai-v1';
const SHELL = [
  '/',
  '/manifest.webmanifest',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE);
      await Promise.allSettled(SHELL.map((url) => cache.add(url)));
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)));
      await self.clients.claim();
    })(),
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  // API и файлы загрузок всегда идут в сеть
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/uploads/')) return;

  // Навигация: сеть → кеш (офлайн-оболочка)
  if (request.mode === 'navigate') {
    event.respondWith(
      (async () => {
        try {
          return await fetch(request);
        } catch {
          const cache = await caches.open(CACHE);
          return (
            (await cache.match('/')) ||
            (await cache.match('/index.html')) ||
            new Response('Нет соединения. Откройте приложение позже.', {
              status: 503,
              headers: { 'Content-Type': 'text/plain; charset=utf-8' },
            })
          );
        }
      })(),
    );
    return;
  }

  // Статика с хешем в имени: кеш → сеть, с фоновым обновлением
  event.respondWith(
    (async () => {
      const cache = await caches.open(CACHE);
      const cached = await cache.match(request);
      const network = fetch(request)
        .then((response) => {
          if (response.ok) void cache.put(request, response.clone());
          return response;
        })
        .catch(() => cached);
      return cached || network;
    })(),
  );
});
