import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError, getCookie } from './client';

function jsonResponse(data: unknown, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(data),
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

  it('читает куки через getCookie', () => {
    document.cookie = 'sa_csrf=hello-world; path=/';
    expect(getCookie('sa_csrf')).toBe('hello-world');
    expect(getCookie('missing_cookie')).toBeNull();
  });
});
