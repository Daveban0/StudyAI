/// <reference types="vitest" />
import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    // Превью жёстко привязано к :5173 — не «уезжаем» на 5174, если порт занят
    strictPort: true,
    // Домены туннеля/превью (Arena, E2B) должны приниматься dev-сервером,
    // иначе Vite отвечает 403 «Blocked request» при открытии по внешнему URL.
    allowedHosts: ['.e2b.app', '.arena.ai', 'localhost', '127.0.0.1'],
    // Проксируем API на backend — frontend никогда не ходит напрямую в БД/ИИ
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        // SSE: не буферизуем
        configure: (proxy) => {
          proxy.on('proxyRes', (proxyRes) => {
            proxyRes.headers['x-accel-buffering'] = 'no';
          });
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/test/setup.ts',
    css: false,
  },
});
