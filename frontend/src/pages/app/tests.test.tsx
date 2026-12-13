import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import TestsPage from './TestsPage';
import { useAuthStore, AuthUser } from '../../store/authStore';

const user: AuthUser = {
  id: 1,
  email: 't@example.com',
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

describe('Тесты', () => {
  it('показывает пустое состояние и кнопку создания', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => ({
        ok: true,
        status: 200,
        text: async () => '[]',
        json: async () => [],
      })),
    );
    render(
      <MemoryRouter>
        <TestsPage />
      </MemoryRouter>,
    );
    expect(await screen.findByText(/тестов пока нет/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /создать тест/i })).toBeInTheDocument();
  });

  it('открывает форму генерации со шаблонами', async () => {
    const templates = [
      { id: 'math-equations', name: 'Математика: уравнения', subject: 'математика' },
    ];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        const body = url.includes('templates')
          ? JSON.stringify(templates)
          : '[]';
        return {
          ok: true,
          status: 200,
          text: async () => body,
          json: async () => JSON.parse(body),
        };
      }),
    );
    render(
      <MemoryRouter>
        <TestsPage />
      </MemoryRouter>,
    );
    await screen.findByText(/тестов пока нет/i);
    fireEvent.click(screen.getByRole('button', { name: /создать тест/i }));
    expect(screen.getByLabelText('Тема')).toBeInTheDocument();
    expect(screen.getByLabelText('Сложность')).toBeInTheDocument();
    expect(screen.getByLabelText('Вопросов')).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /сгенерировать тест/i }),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByLabelText(/шаблон/i)).toBeInTheDocument(),
    );
  });
});
