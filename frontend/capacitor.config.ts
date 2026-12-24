import type { CapacitorConfig } from '@capacitor/cli';

/**
 * Обёртка для Android-приложения (APK).
 *
 * Приложение — это нативная оболочка, которая открывает развёрнутый сайт
 * Study AI. Адрес берётся из переменной окружения APP_URL на этапе сборки
 * (GitHub Actions передаёт его из параметра запуска), поэтому в APK не нужно
 * ничего пересобирать при переезде сайта на другой домен.
 *
 * Локальная сборка:
 *   APP_URL="https://ваш-сайт" npm run build && npx cap sync android
 */
const appUrl = (process.env.APP_URL ?? '').trim();

const config: CapacitorConfig = {
  appId: 'ai.studyai.tutor',
  appName: 'Study AI',
  webDir: 'dist',
  bundledWebRuntime: false,
  android: {
    allowMixedContent: false,
    backgroundColor: '#0f172a',
  },
  ...(appUrl
    ? {
        server: {
          url: appUrl,
          androidScheme: 'https',
          cleartext: false,
        },
      }
    : {}),
};

export default config;
