import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  api,
  ApiError,
  clearAuthTokens,
  getCookie,
  hasAuthToken,
  loadAuthTokens,
  setAuthTokens,
} from './client';

function jsonResponse(data: unknown, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(data),
    json: async () => data,
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = 'sa_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/';
});

describe('API-клиент', () => {
  it('unsafe-запрос получает X-CSRF-Token из куки и credentials: include', async () => {
    document.cookie = 'sa_csrf=csrf-test-value; path=/';
    const fetchMock = vi.fn(async () => jsonResponse({ ok: true }));
    vi.stubGlobal('fetch', fetchMock);

    const res = await api.post<{ ok: boolean }>('/things', { a: 1 });

    expect(res.ok).toBe(true);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [
      string,
      RequestInit,
    ];
    expect(url).toBe('/api/v1/things');
    expect(init.credentials).toBe('include');
    expect((init.headers as Record<string, string>)['X-CSRF-Token']).toBe(
      'csrf-test-value',
    );
    expect(init.body).toBe(JSON.stringify({ a: 1 }));
  });

  it('GET не требует CSRF-заголовок', async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ items: [] }));
    vi.stubGlobal('fetch', fetchMock);

    await api.get('/items');
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    const headers = (init.headers ?? {}) as Record<string, string>;
    expect(headers['X-CSRF-Token']).toBeUndefined();
  });

  it('при 403 csrf_failed обновляет токен и повторяет запрос один раз', async () => {
    document.cookie = 'sa_csrf=stale-token; path=/';
    let posts = 0;
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/auth/csrf')) {
        // Сервер выдаёт новый токен
        document.cookie = 'sa_csrf=fresh-token; path=/';
        return jsonResponse({ csrf_token: 'fresh-token' });
      }
      posts += 1;
      return posts === 1
        ? jsonResponse({ detail: 'Недействительный CSRF-токен', code: 'csrf_failed' }, 403)
        : jsonResponse({ ok: true });
    });
    vi.stubGlobal('fetch', fetchMock);

    const res = await api.post<{ ok: boolean }>('/auth/register', { email: 'a@b.c' });

    expect(res.ok).toBe(true);
    expect(posts).toBe(2);
    const retryCall = fetchMock.mock.calls.filter(([u]) =>
      String(u).includes('/auth/register'),
    )[1] as unknown as [string, RequestInit];
    expect((retryCall[1].headers as Record<string, string>)['X-CSRF-Token']).toBe(
      'fresh-token',
    );
  });

  it('если браузер не сохраняет cookie — понятная ошибка вместо «обновите страницу»', async () => {
    // Браузер блокирует сторонние cookie: после /auth/csrf куки нет
    document.cookie = 'sa_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/';
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        if (String(input).includes('/auth/csrf')) return jsonResponse({});
        return jsonResponse(
          { detail: 'Недействительный CSRF-токен.', code: 'csrf_failed' },
          403,
        );
      }),
    );

    await expect(api.post('/auth/register', { email: 'a@b.c' })).rejects.toMatchObject({
      status: 403,
      code: 'csrf_cookie_blocked',
    });
    await expect(api.post('/auth/register', {})).rejects.toThrow(/отдельной вкладке/i);
  });

  it('при 401 пытается обновить сессию и повторяет запрос', async () => {
    document.cookie = 'sa_csrf=csrf-value; path=/';
    const fetchMock = vi
      .fn()
      // первый вызов /auth/me → 401
      .mockResolvedValueOnce(jsonResponse({ detail: 'unauthorized' }, 401))
      // refresh → 200
      .mockResolvedValueOnce(jsonResponse({ ok: true }))
      // повтор /auth/me → 200
      .mockResolvedValueOnce(jsonResponse({ id: 7, name: 'Анна' }));
    vi.stubGlobal('fetch', fetchMock);

    const user = await api.get<{ id: number }>('/auth/me');

    expect(user.id).toBe(7);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    const refreshCall = fetchMock.mock.calls[1] as unknown as [string, RequestInit];
    expect(refreshCall[0]).toBe('/api/v1/auth/refresh');
    expect(refreshCall[1].method).toBe('POST');
  });

  it('превращает ошибку сервера в ApiError с русским сообщением', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        jsonResponse({ detail: 'Неверный email или пароль.', code: 'x' }, 401),
      ),
    );

    await expect(api.post('/auth/login', {})).rejects.toThrowError(ApiError);
    await expect(api.post('/auth/login', {})).rejects.toThrow(
      'Неверный email или пароль.',
    );
  });

  it('в режиме без cookie отправляет Authorization и хранит токены', async () => {
    setAuthTokens('access-123', 'refresh-456');
    const fetchMock = vi.fn(async () => jsonResponse({ items: [] }));
    vi.stubGlobal('fetch', fetchMock);

    await api.get('/goals');

    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    const headers = (init.headers ?? {}) as Record<string, string>;
    expect(headers.Authorization).toBe('Bearer access-123');
    expect(headers['X-Auth-Mode']).toBe('bearer');
    expect(window.sessionStorage.getItem('sa_access')).toBe('access-123');
    clearAuthTokens();
    expect(window.sessionStorage.getItem('sa_access')).toBeNull();
  });

  it('без Storage держит токен в URL-фрагменте (переживает перезагрузку)', () => {
    const setItem = vi
      .spyOn(Storage.prototype, 'setItem')
      .mockImplementation(() => {
        throw new Error('Storage запрещён');
      });
    setAuthTokens('access-hash', 'refresh-hash');
    expect(window.location.hash).toContain('access=access-hash');
    expect(window.location.hash).toContain('refresh=refresh-hash');

    setItem.mockRestore();
    // «перезагрузка»: чистим память модуля и читаем из адреса
    clearAuthTokens();
    window.localStorage.clear();
    window.sessionStorage.clear();
    window.location.hash = '#access=access-hash&refresh=refresh-hash';
    loadAuthTokens();
    expect(hasAuthToken()).toBe(true);
    clearAuthTokens();
  });

  it('читает куки через getCookie', () => {
    document.cookie = 'sa_csrf=hello-world; path=/';
    expect(getCookie('sa_csrf')).toBe('hello-world');
    expect(getCookie('missing_cookie')).toBeNull();
  });
});
