import { beforeEach, describe, expect, it } from 'vitest';
import { applyTheme, useThemeStore } from './themeStore';

describe('Хранилище темы', () => {
  beforeEach(() => {
    useThemeStore.setState({ theme: 'light' });
    document.documentElement.classList.remove('dark');
    localStorage.clear();
  });

  it('по умолчанию светлая тема', () => {
    expect(useThemeStore.getState().theme).toBe('light');
  });

  it('toggleTheme переключает тему и применяет класс .dark к <html>', () => {
    useThemeStore.getState().toggleTheme();
    expect(useThemeStore.getState().theme).toBe('dark');
    expect(document.documentElement.classList.contains('dark')).toBe(true);

    useThemeStore.getState().toggleTheme();
    expect(useThemeStore.getState().theme).toBe('light');
    expect(document.documentElement.classList.contains('dark')).toBe(false);
  });

  it('setTheme устанавливает конкретную тему', () => {
    useThemeStore.getState().setTheme('dark');
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    applyTheme('light');
    expect(document.documentElement.classList.contains('dark')).toBe(false);
  });
});
