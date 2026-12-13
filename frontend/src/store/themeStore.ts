import { create } from 'zustand';
import { persist } from 'zustand/middleware';

export type Theme = 'light' | 'dark';

const STORAGE_KEY = 'study-ai-theme';

interface ThemeState {
  theme: Theme;
  setTheme: (theme: Theme) => void;
  toggleTheme: () => void;
}

/** Применяет тему к <html> (класс .dark). */
export function applyTheme(theme?: Theme): void {
  const root = document.documentElement;
  const target =
    theme ?? (root.classList.contains('dark') ? 'dark' : 'light');
  root.classList.toggle('dark', target === 'dark');
}

export const useThemeStore = create<ThemeState>()(
  persist(
    (set, get) => ({
      theme: 'light',
      setTheme: (theme) => {
        set({ theme });
        applyTheme(theme);
      },
      toggleTheme: () => {
        const next: Theme = get().theme === 'light' ? 'dark' : 'light';
        set({ theme: next });
        applyTheme(next);
      },
    }),
    {
      name: STORAGE_KEY,
      onRehydrateStorage: () => (state) => {
        // Синхронизируем DOM после восстановления из localStorage;
        // если данных нет — учитываем системную настройку
        if (!state) {
          const prefersDark = window.matchMedia(
            '(prefers-color-scheme: dark)',
          ).matches;
          applyTheme(prefersDark ? 'dark' : 'light');
        } else {
          applyTheme(state.theme);
        }
      },
    },
  ),
);
