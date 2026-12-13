import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import SettingsPage from './SettingsPage';
import OnboardingPage from './OnboardingPage';
import { useAuthStore, AuthUser } from '../../store/authStore';

const testUser: AuthUser = {
  id: 1,
  email: 'student@example.com',
  name: 'Анна',
  role: 'user',
  is_blocked: false,
  is_onboarded: true,
  created_at: '2026-12-13T00:00:00Z',
};

const profileResponse = {
  id: 1,
  email: 'student@example.com',
  name: 'Анна',
  role: 'user',
  is_onboarded: true,
  timezone: 'Europe/Moscow',
  grade: '9 класс',
  education_level: 'старшая школа',
  study_goals: 'Поступить в вуз',
  explanation_format: 'подробно с примерами',
  theme: 'light',
  notify_browser: true,
  notify_email: false,
  subjects: ['математика', 'физика'],
};

beforeEach(() => {
  useAuthStore.setState({ user: testUser, status: 'authenticated' });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('Настройки и профиль', () => {
  it('загружает профиль и показывает данные пользователя', async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      status: 200,
      text: async () => JSON.stringify(profileResponse),
    }));
    vi.stubGlobal('fetch', fetchMock);

    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>,
    );

    expect(await screen.findByLabelText(/часовой пояс/i)).toHaveValue(
      'Europe/Moscow',
    );
    expect(screen.getByLabelText(/^имя/i)).toHaveValue('Анна');
    expect(
      screen.getByRole('heading', { name: /удаление аккаунта/i }),
    ).toBeInTheDocument();
    // API-ключей и секретов в интерфейсе нет — просто убеждаемся,
    // что форма смены пароля на месте
    expect(screen.getByLabelText(/текущий пароль/i)).toBeInTheDocument();
  });
});

describe('Онбординг', () => {
  it('предлагает заполнить профиль с автоопределённым часовым поясом', () => {
    render(
      <MemoryRouter>
        <OnboardingPage />
      </MemoryRouter>,
    );

    expect(
      screen.getByRole('heading', { name: /добро пожаловать/i }),
    ).toBeInTheDocument();
    const tz = screen.getByLabelText(/часовой пояс/i) as HTMLInputElement;
    expect(tz.value.length).toBeGreaterThan(0); // автоопределение из браузера
    expect(screen.getByLabelText(/учебные цели/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /начать учиться/i })).toBeInTheDocument();
  });
});
