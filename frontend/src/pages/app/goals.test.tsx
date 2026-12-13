import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import GoalsPage from './GoalsPage';
import { useAuthStore, AuthUser } from '../../store/authStore';

const user: AuthUser = {
  id: 1,
  email: 'g@example.com',
  name: 'Гоша',
  role: 'user',
  is_blocked: false,
  is_onboarded: true,
  created_at: '2026-12-13T00:00:00Z',
};

const goal = {
  id: 7,
  title: 'Пройти 20 тестов',
  description: null,
  target_value: 20,
  current_value: 5,
  unit: 'тестов',
  deadline: null,
  status: 'active',
  progress_percent: 25,
  is_overdue: false,
};

beforeEach(() => {
  useAuthStore.setState({ user, status: 'authenticated' });
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

function stub(routes: Record<string, unknown | (() => unknown)>) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? 'GET').toUpperCase();
    const key = `${method} ${url.split('?')[0]}`;
    const found = routes[key] ?? routes[`${method} ${url}`];
    const body =
      typeof found === 'function' ? (found as () => unknown)() : found ?? [];
    return {
      ok: true,
      status: 200,
      text: async () => JSON.stringify(body),
      json: async () => body,
    };
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

describe('Цели', () => {
  it('показывает пустое состояние', async () => {
    stub({ 'GET /api/v1/goals': [] });
    render(
      <MemoryRouter>
        <GoalsPage />
      </MemoryRouter>,
    );
    expect(await screen.findByText(/целей пока нет/i)).toBeInTheDocument();
  });

  it('показывает прогресс цели', async () => {
    stub({ 'GET /api/v1/goals': [goal] });
    render(
      <MemoryRouter>
        <GoalsPage />
      </MemoryRouter>,
    );
    expect(await screen.findByText('Пройти 20 тестов')).toBeInTheDocument();
    expect(screen.getByText(/5 \/ 20 тестов \(25%\)/)).toBeInTheDocument();
    const bar = screen.getByRole('progressbar');
    expect(bar).toHaveAttribute('aria-valuenow', '25');
  });

  it('отправляет +1 прогресса', async () => {
    const fetchMock = stub({
      'GET /api/v1/goals': [goal],
      'POST /api/v1/goals/7/progress': { ...goal, current_value: 6 },
    });
    render(
      <MemoryRouter>
        <GoalsPage />
      </MemoryRouter>,
    );
    await screen.findByText('Пройти 20 тестов');
    fireEvent.click(screen.getByRole('button', { name: /добавить прогресс/i }));
    await waitFor(() => {
      const call = fetchMock.mock.calls.find(([u]) =>
        String(u).includes('/goals/7/progress'),
      );
      expect(call).toBeTruthy();
      expect(JSON.parse(String(call?.[1]?.body)).delta).toBe(1);
    });
  });

  it('создаёт цель через форму', async () => {
    let list: unknown[] = [];
    const fetchMock = stub({
      'GET /api/v1/goals': () => list,
      'POST /api/v1/goals': () => {
        const created = { ...goal, id: 8, title: 'Новая цель' };
        list = [created];
        return created;
      },
    });
    render(
      <MemoryRouter>
        <GoalsPage />
      </MemoryRouter>,
    );
    await screen.findByText(/целей пока нет/i);
    fireEvent.click(screen.getByRole('button', { name: /новая цель/i }));
    fireEvent.change(screen.getByLabelText(/название/i), {
      target: { value: 'Новая цель' },
    });
    fireEvent.click(screen.getByRole('button', { name: /создать цель/i }));
    expect(await screen.findByText('Новая цель')).toBeInTheDocument();
    const post = fetchMock.mock.calls.find(
      ([u, init]) => String(u) === '/api/v1/goals' && init?.method === 'POST',
    );
    expect(JSON.parse(String(post?.[1]?.body)).title).toBe('Новая цель');
  });

  it('отмечает цель выполненной', async () => {
    let list: unknown[] = [goal];
    const fetchMock = stub({
      'GET /api/v1/goals': () => list,
      'PATCH /api/v1/goals/7': () => {
        list = [{ ...goal, status: 'done' }];
        return list[0];
      },
    });
    render(
      <MemoryRouter>
        <GoalsPage />
      </MemoryRouter>,
    );
    await screen.findByText('Пройти 20 тестов');
    fireEvent.click(screen.getByRole('button', { name: /готово/i }));
    expect(await screen.findByText('Выполнена')).toBeInTheDocument();
    const patch = fetchMock.mock.calls.find(
      ([, init]) => init?.method === 'PATCH',
    );
    expect(JSON.parse(String(patch?.[1]?.body)).status).toBe('done');
  });
});
