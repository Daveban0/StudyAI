import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import DashboardPage from './DashboardPage';
import { useAuthStore, AuthUser } from '../../store/authStore';

const user: AuthUser = {
  id: 1,
  email: 'd@example.com',
  name: 'Даша',
  role: 'user',
  is_blocked: false,
  is_onboarded: true,
  created_at: '2026-12-13T00:00:00Z',
};

const summary = {
  streak_days: 3,
  total_ai_requests: 12,
  total_tests: 4,
  avg_test_percent: 82.5,
  total_study_minutes: 120,
  total_notes: 2,
  total_chat_messages: 8,
  total_tasks_solved: 9,
  activity: [],
  subjects: [],
  comparison: [],
};

beforeEach(() => {
  useAuthStore.setState({ user, status: 'authenticated' });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function stub(routes: Record<string, unknown>) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      const key = Object.keys(routes).find((k) => url.startsWith(`/api/v1${k}`));
      const body = key ? routes[key] : [];
      return {
        ok: true,
        status: 200,
        text: async () => JSON.stringify(body),
        json: async () => body,
      };
    }),
  );
}

describe('Главная (дашборд)', () => {
  it('приветствует и показывает метрики и стрик', async () => {
    stub({
      '/stats/summary': summary,
      '/schedule': [],
      '/goals': [],
      '/study-sessions/today': { seconds: 2700 },
      '/quizzes': [],
    });
    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>,
    );
    expect(await screen.findByText(/дней подряд/i)).toBeInTheDocument();
    expect(await screen.findByText(/🔥 3/)).toBeInTheDocument();
    expect(await screen.findByText('4')).toBeInTheDocument();
    expect(screen.getByText('82.5%')).toBeInTheDocument();
    expect(screen.getByText('45 мин')).toBeInTheDocument();
  });

  it('показывает призыв к действию при пустых данных', async () => {
    stub({
      '/stats/summary': { ...summary, streak_days: 0 },
      '/schedule': [],
      '/goals': [],
      '/study-sessions/today': { seconds: 0 },
      '/quizzes': [],
    });
    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>,
    );
    expect(await screen.findByText(/событий нет/i)).toBeInTheDocument();
    expect(screen.getByText(/активных целей нет/i)).toBeInTheDocument();
  });
});
