import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import AdminPage from './AdminPage';
import { useAuthStore, AuthUser } from '../../store/authStore';

const admin: AuthUser = {
  id: 1,
  email: 'admin@example.com',
  name: 'Админ',
  role: 'admin',
  is_blocked: false,
  is_onboarded: true,
  created_at: '2026-12-13T00:00:00Z',
};

beforeEach(() => {
  useAuthStore.setState({ user: admin, status: 'authenticated' });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

interface FakeResponse {
  status: number;
  body: unknown;
}

/** Мини-роутер fetch для админки: url → JSON. */
function mockFetch(routes: Record<string, FakeResponse>) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? 'GET').toUpperCase();
    const key = `${method} ${url}`;
    const match =
      routes[key] ??
      Object.entries(routes).find(([k]) => url.startsWith(k.split(' ')[1]))?.[1];
    const res = match ?? { status: 404, body: { detail: 'not found' } };
    return {
      ok: res.status < 400,
      status: res.status,
      text: async () => JSON.stringify(res.body),
      json: async () => res.body,
    };
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

const overview = {
  users_total: 12,
  users_active_30d: 5,
  users_blocked: 1,
  ai_requests_today: 34,
  tests_today: 2,
  notes_total: 7,
  database: 'ok',
  redis: 'ok',
  scheduler_running: true,
  ai_chat_configured: true,
  ai_vision_configured: false,
  recent_errors: [],
};

const aiSettings = {
  scope: 'chat',
  use_env: true,
  provider: 'openai_compatible',
  base_url: 'https://api.groq.com/openai/v1',
  model: 'llama-3.3-70b-versatile',
  api_key_configured: true,
  api_key_masked: 'gsk-***4321',
  timeout: 60,
  temperature: 0.7,
  max_tokens: 2048,
  extra_headers: {},
  updated_at: null,
  source: 'env',
  env: { provider: 'openai_compatible', model: 'llama-3.3-70b-versatile' },
};

describe('Админ-панель', () => {
  it('показывает метрики обзора', async () => {
    mockFetch({ 'GET /api/v1/admin/overview': { status: 200, body: overview } });
    render(
      <MemoryRouter>
        <AdminPage />
      </MemoryRouter>,
    );
    expect(await screen.findByText('34')).toBeInTheDocument();
    expect(screen.getByText(/пользователей/i)).toBeInTheDocument();
    expect(screen.getByText(/ошибок нет/i)).toBeInTheDocument();
  });

  it('загружает настройки ИИ и маскирует ключ', async () => {
    mockFetch({
      'GET /api/v1/admin/overview': { status: 200, body: overview },
      'GET /api/v1/admin/ai-settings/chat': { status: 200, body: aiSettings },
    });
    render(
      <MemoryRouter>
        <AdminPage />
      </MemoryRouter>,
    );
    await screen.findByText('34');
    fireEvent.click(screen.getByRole('tab', { name: /ии-провайдер/i }));
    expect(await screen.findByDisplayValue('llama-3.3-70b-versatile')).toBeInTheDocument();
    expect(screen.getByText(/gsk-\*\*\*4321/)).toBeInTheDocument();
    // Поле ключа пустое — ключ не приходит на frontend
    const keyInput = screen.getByLabelText(/api-ключ/i) as HTMLInputElement;
    expect(keyInput.value).toBe('');
  });

  it('сохраняет настройки ИИ (PUT) и показывает уведомление', async () => {
    const saved = { ...aiSettings, source: 'db', use_env: false };
    const fetchMock = mockFetch({
      'GET /api/v1/admin/overview': { status: 200, body: overview },
      'GET /api/v1/admin/ai-settings/chat': { status: 200, body: aiSettings },
      'PUT /api/v1/admin/ai-settings/chat': { status: 200, body: saved },
    });
    render(
      <MemoryRouter>
        <AdminPage />
      </MemoryRouter>,
    );
    await screen.findByText('34');
    fireEvent.click(screen.getByRole('tab', { name: /ии-провайдер/i }));
    await screen.findByDisplayValue('llama-3.3-70b-versatile');
    fireEvent.change(screen.getByLabelText(/ключ \(вручную\)/i), {
      target: { value: 'sk-new-key-111111' },
    });
    fireEvent.click(screen.getByRole('button', { name: /^сохранить$/i }));
    expect(await screen.findByText(/настройки сохранены/i)).toBeInTheDocument();
    const putCall = fetchMock.mock.calls.find(
      ([, init]) => (init?.method ?? 'GET') === 'PUT',
    );
    expect(putCall).toBeTruthy();
    const body = JSON.parse(String(putCall?.[1]?.body));
    expect(body.api_key).toBe('sk-new-key-111111');
    expect(body.model).toBe('llama-3.3-70b-versatile');
  });

  it('подключает ИИ по одному ключу без выбора модели', async () => {
    const connected = { ...aiSettings, source: 'db', use_env: false, model: 'llama-3.3-70b-versatile' };
    const fetchMock = mockFetch({
      'GET /api/v1/admin/overview': { status: 200, body: overview },
      'GET /api/v1/admin/ai-settings/chat': { status: 200, body: aiSettings },
      'POST /api/v1/admin/ai-settings/chat/connect': {
        status: 200,
        body: {
          ok: true,
          provider: 'openai_compatible',
          provider_label: 'Groq',
          model: 'llama-3.3-70b-versatile',
          base_url: 'https://api.groq.com/openai/v1',
          latency_ms: 180,
          error: null,
          settings: connected,
        },
      },
    });
    render(
      <MemoryRouter>
        <AdminPage />
      </MemoryRouter>,
    );
    await screen.findByText('34');
    fireEvent.click(screen.getByRole('tab', { name: /ии-провайдер/i }));

    // Главный путь: одно поле ключа и одна кнопка, никакого выбора модели
    const keyInput = await screen.findByLabelText(/^api-ключ$/i);
    fireEvent.change(keyInput, { target: { value: 'gsk_test-key-123456' } });
    fireEvent.click(screen.getByRole('button', { name: /^подключить$/i }));

    expect(await screen.findByText(/подключено: groq/i)).toBeInTheDocument();
    const connectCall = fetchMock.mock.calls.find(([url, init]) =>
      String(url).includes('/ai-settings/chat/connect') && init?.method === 'POST',
    );
    expect(connectCall).toBeTruthy();
    // В запрос уходит только ключ — провайдер и модель определяет сервер
    expect(JSON.parse(String(connectCall?.[1]?.body))).toEqual({
      api_key: 'gsk_test-key-123456',
    });
  });

  it('передаёт адрес и модель для Arena API или своего шлюза', async () => {
    const fetchMock = mockFetch({
      'GET /api/v1/admin/overview': { status: 200, body: overview },
      'GET /api/v1/admin/ai-settings/chat': { status: 200, body: aiSettings },
      'POST /api/v1/admin/ai-settings/chat/connect': {
        status: 200,
        body: {
          ok: true,
          provider: 'openai_compatible',
          provider_label: 'Arena API',
          model: 'arena-chat-1',
          base_url: 'https://api.arena.ai/v1',
          latency_ms: 210,
          error: null,
          settings: { ...aiSettings, source: 'db', use_env: false, model: 'arena-chat-1' },
        },
      },
    });
    render(
      <MemoryRouter>
        <AdminPage />
      </MemoryRouter>,
    );
    await screen.findByText('34');
    fireEvent.click(screen.getByRole('tab', { name: /ии-провайдер/i }));

    fireEvent.change(await screen.findByLabelText(/^api-ключ$/i), {
      target: { value: 'arena-key-123456789' },
    });
    fireEvent.change(screen.getByLabelText(/адрес api \(base url\)/i), {
      target: { value: 'https://api.arena.ai/v1' },
    });
    fireEvent.change(screen.getByLabelText(/модель \(необязательно\)/i), {
      target: { value: 'arena-chat-1' },
    });
    fireEvent.click(screen.getByRole('button', { name: /^подключить$/i }));

    expect(await screen.findByText(/подключено: arena api/i)).toBeInTheDocument();
    const connectCall = fetchMock.mock.calls.find(([url, init]) =>
      String(url).includes('/connect') && init?.method === 'POST',
    );
    expect(JSON.parse(String(connectCall?.[1]?.body))).toEqual({
      api_key: 'arena-key-123456789',
      base_url: 'https://api.arena.ai/v1',
      model: 'arena-chat-1',
    });
  });

  it('показывает результат проверки соединения', async () => {
    mockFetch({
      'GET /api/v1/admin/overview': { status: 200, body: overview },
      'GET /api/v1/admin/ai-settings/chat': { status: 200, body: aiSettings },
      'POST /api/v1/admin/ai-settings/chat/test': {
        status: 200,
        body: {
          ok: true,
          provider: 'openai_compatible',
          model: 'llama-3.3-70b-versatile',
          latency_ms: 240,
          reply_preview: 'pong',
          error: null,
        },
      },
    });
    render(
      <MemoryRouter>
        <AdminPage />
      </MemoryRouter>,
    );
    await screen.findByText('34');
    fireEvent.click(screen.getByRole('tab', { name: /ии-провайдер/i }));
    await screen.findByDisplayValue('llama-3.3-70b-versatile');
    fireEvent.click(screen.getByRole('button', { name: /проверить соединение/i }));
    expect(await screen.findByText(/соединение работает \(240 мс\)/i)).toBeInTheDocument();
    expect(screen.getByText(/ответ: pong/i)).toBeInTheDocument();
  });

  it('показывает ошибку проверки соединения', async () => {
    mockFetch({
      'GET /api/v1/admin/overview': { status: 200, body: overview },
      'GET /api/v1/admin/ai-settings/chat': { status: 200, body: aiSettings },
      'POST /api/v1/admin/ai-settings/chat/test': {
        status: 200,
        body: {
          ok: false,
          provider: 'openai_compatible',
          model: 'm',
          latency_ms: 90,
          reply_preview: '',
          error: 'Неверный API-ключ провайдера.',
        },
      },
    });
    render(
      <MemoryRouter>
        <AdminPage />
      </MemoryRouter>,
    );
    await screen.findByText('34');
    fireEvent.click(screen.getByRole('tab', { name: /ии-провайдер/i }));
    await screen.findByDisplayValue('llama-3.3-70b-versatile');
    fireEvent.click(screen.getByRole('button', { name: /проверить соединение/i }));
    expect(await screen.findByText(/ошибка соединения/i)).toBeInTheDocument();
    expect(screen.getByText(/неверный api-ключ/i)).toBeInTheDocument();
  });

  it('сохраняет лимиты', async () => {
    const fetchMock = mockFetch({
      'GET /api/v1/admin/overview': { status: 200, body: overview },
      'GET /api/v1/admin/limits': {
        status: 200,
        body: { ai_daily_limit: 300, ai_hourly_limit: 40, auth_rate_limit: 10 },
      },
      'PUT /api/v1/admin/limits': {
        status: 200,
        body: { ai_daily_limit: 500, ai_hourly_limit: 50, auth_rate_limit: 20 },
      },
    });
    render(
      <MemoryRouter>
        <AdminPage />
      </MemoryRouter>,
    );
    await screen.findByText('34');
    fireEvent.click(screen.getByRole('tab', { name: /лимиты/i }));
    const daily = (await screen.findByLabelText(/в день/i)) as HTMLInputElement;
    expect(daily.value).toBe('300');
    fireEvent.change(daily, { target: { value: '500' } });
    fireEvent.click(screen.getByRole('button', { name: /сохранить лимиты/i }));
    expect(await screen.findByText(/лимиты обновлены/i)).toBeInTheDocument();
    const putCall = fetchMock.mock.calls.find(
      ([u, init]) => String(u).includes('/admin/limits') && init?.method === 'PUT',
    );
    expect(JSON.parse(String(putCall?.[1]?.body)).ai_daily_limit).toBe(500);
  });

  it('блокирует пользователя', async () => {
    const users = {
      items: [
        {
          id: 2,
          email: 'bad@example.com',
          name: 'Вася',
          role: 'user',
          is_blocked: false,
          is_onboarded: true,
          created_at: '2026-12-01T00:00:00Z',
          last_login_at: null,
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
    };
    const fetchMock = mockFetch({
      'GET /api/v1/admin/overview': { status: 200, body: overview },
      'GET /api/v1/admin/users': { status: 200, body: users },
      'POST /api/v1/admin/users/2/block': {
        status: 200,
        body: { ...users.items[0], is_blocked: true },
      },
    });
    render(
      <MemoryRouter>
        <AdminPage />
      </MemoryRouter>,
    );
    await screen.findByText('34');
    fireEvent.click(screen.getByRole('tab', { name: /пользователи/i }));
    expect(await screen.findByText('bad@example.com')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /заблокировать/i }));
    await waitFor(() => {
      const call = fetchMock.mock.calls.find(([u]) =>
        String(u).includes('/admin/users/2/block'),
      );
      expect(call).toBeTruthy();
    });
  });

  it('отправляет объявление и показывает охват', async () => {
    mockFetch({
      'GET /api/v1/admin/overview': { status: 200, body: overview },
      'GET /api/v1/admin/announcements': { status: 200, body: [] },
      'POST /api/v1/admin/announcements': {
        status: 200,
        body: {
          id: 1,
          title: 'Новые темы',
          body: '',
          link: null,
          is_active: true,
          created_at: '2026-12-13T10:00:00Z',
          delivered_to: 12,
        },
      },
    });
    render(
      <MemoryRouter>
        <AdminPage />
      </MemoryRouter>,
    );
    await screen.findByText('34');
    fireEvent.click(screen.getByRole('tab', { name: /объявления/i }));
    await screen.findByText(/объявлений ещё не было/i);
    fireEvent.change(screen.getByLabelText(/заголовок/i), {
      target: { value: 'Новые темы' },
    });
    fireEvent.click(screen.getByRole('button', { name: /отправить объявление/i }));
    expect(await screen.findByText(/отправлено 12 пользователям/i)).toBeInTheDocument();
  });

  it('показывает ошибку доступа', async () => {
    mockFetch({
      'GET /api/v1/admin/overview': {
        status: 403,
        body: { detail: 'Требуются права администратора.' },
      },
    });
    render(
      <MemoryRouter>
        <AdminPage />
      </MemoryRouter>,
    );
    expect(await screen.findByRole('alert')).toHaveTextContent(
      /права администратора/i,
    );
  });
});
