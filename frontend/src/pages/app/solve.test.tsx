import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import SolvePage from './SolvePage';
import { useAuthStore, AuthUser } from '../../store/authStore';

const user: AuthUser = {
  id: 1,
  email: 's@example.com',
  name: 'Анна',
  role: 'user',
  is_blocked: false,
  is_onboarded: true,
  created_at: '2026-12-13T00:00:00Z',
};

beforeEach(() => {
  useAuthStore.setState({ user, status: 'authenticated' });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('Решить по фото / файлу', () => {
  it('показывает зону загрузки и предупреждение, если vision не настроен', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => ({
        ok: true,
        status: 200,
        text: async () =>
          JSON.stringify({
            configured: false,
            message: 'Разбор фото не настроен администратором: загрузка PDF/TXT/MD доступна, фото — нет.',
          }),
      })),
    );

    render(
      <MemoryRouter>
        <SolvePage />
      </MemoryRouter>,
    );

    expect(
      screen.getByRole('heading', { name: /решить по фото/i }),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /выбрать файл/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /снять фото/i })).toBeInTheDocument();
    // Честное предупреждение о vision
    expect(await screen.findByText(/vision не настроен|разбор фото не настроен/i)).toBeInTheDocument();
    expect(screen.getByText(/PDF, TXT/i)).toBeInTheDocument();
  });
});
