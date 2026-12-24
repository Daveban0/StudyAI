/// <reference types="vitest" />
import { defineConfig } from 'vitest/config';
import type { ProxyOptions } from 'vite';
import react from '@vitejs/plugin-react';

// Домены туннеля/превью (Arena, E2B) должны приниматься сервером,
// иначе Vite отвечает 403 «Blocked request» при открытии по внешнему URL.
const allowedHosts = ['.e2b.app', '.arena.ai', 'localhost', '127.0.0.1'];

// API проксируется на backend — frontend никогда не ходит напрямую в БД/ИИ
const apiProxy: Record<string, ProxyOptions> = {
  '/api': {
    target: 'http://localhost:8000',
    changeOrigin: true,
    // SSE: не буферизуем поток
    configure: (proxy) => {
      proxy.on('proxyRes', (proxyRes) => {
        proxyRes.headers['x-accel-buffering'] = 'no';
      });
    },
  },
};

export default defineConfig({
  // Базовый путь. По умолчанию корень — так сайт работает и в Docker/nginx,
  // и в Codespaces, и в превью. Для хостинга в подкаталоге (например,
  // GitHub Pages) соберите с VITE_BASE=/StudyAI/: npm run build.
  base: process.env.VITE_BASE ?? '/',
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    // Превью жёстко привязано к :5173 — не «уезжаем» на 5174, если порт занят
    strictPort: true,
    allowedHosts,
    proxy: apiProxy,
  },
  // Превью работает на production-сборке: имена файлов содержат хеш,
  // поэтому браузер не может подсунуть старый JS из кэша — а именно из-за
  // этого «форма входа» ломалась после обновления кода.
  preview: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    allowedHosts,
    proxy: apiProxy,
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/test/setup.ts',
    css: false,
  },
});
