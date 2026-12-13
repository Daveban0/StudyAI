/**
 * Утилитарный API-клиент Study AI.
 *
 * - все запросы идут на backend (`/api/v1/...`) с credentials: 'include'
 *   (HttpOnly-cookie с JWT);
 * - unsafe-запросы автоматически получают заголовок X-CSRF-Token из куки;
 * - при 401 выполняется одна попытка тихого refresh-сессии и повтор запроса;
 * - API-ключи ИИ НИКОГДА не передаются на frontend.
 */

const API_BASE = '/api/v1';

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

interface RequestOptions {
  body?: unknown;
  signal?: AbortSignal;
  headers?: Record<string, string>;
  /** @internal внутренний флаг — защита от бесконечного retry */
  _retried?: boolean;
}

const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS']);

export function getCookie(name: string): string | null {
  const match = document.cookie.match(
    new RegExp('(?:^|; )' + name + '=([^;]*)'),
  );
  return match ? decodeURIComponent(match[1]) : null;
}

/** Гарантирует наличие CSRF-куки (вызывает GET /auth/csrf при её отсутствии).
 *
 * `force=true` — принудительно запросить новый токен (после ошибки csrf_failed).
 * Возвращает итоговое значение куки (null, если браузер её не сохранил —
 * например, при блокировке сторонних cookie внутри iframe).
 */
export async function ensureCsrf(force = false): Promise<string | null> {
  if (!force && getCookie('sa_csrf')) return getCookie('sa_csrf');
  try {
    await fetch(`${API_BASE}/auth/csrf?ts=${Date.now()}`, {
      credentials: 'include',
      cache: 'no-store',
    });
  } catch {
    /* сеть недоступна — запрос всё равно уйдёт и получит понятную ошибку */
  }
  return getCookie('sa_csrf');
}

async function tryRefresh(): Promise<boolean> {
  try {
    await ensureCsrf();
    const res = await fetch(`${API_BASE}/auth/refresh`, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'X-CSRF-Token': getCookie('sa_csrf') ?? '',
      },
    });
    return res.ok;
  } catch {
    return false;
  }
}

async function request<T>(
  method: string,
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const { body, signal, headers = {}, _retried } = options;
  const isSafe = SAFE_METHODS.has(method);

  if (!isSafe) {
    await ensureCsrf();
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      credentials: 'include',
      headers: {
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(!isSafe ? { 'X-CSRF-Token': getCookie('sa_csrf') ?? '' } : {}),
        ...headers,
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch {
    throw new ApiError(
      'Не удалось связаться с сервером. Проверьте подключение к интернету.',
      0,
      'network_error',
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  const code = (data as { code?: string } | null)?.code;

  // CSRF: токен мог устареть/не сохраниться — обновляем и повторяем один раз
  if (response.status === 403 && !isSafe && !_retried && code === 'csrf_failed') {
    const token = await ensureCsrf(true);
    if (token) {
      return request<T>(method, path, { ...options, _retried: true });
    }
    throw new ApiError(
      'Браузер не сохраняет cookie сайта (заблокированы сторонние cookie ' +
        'внутри встроенного окна). Откройте сайт в отдельной вкладке и ' +
        'разрешите cookie — после этого регистрация и вход заработают.',
      403,
      'csrf_cookie_blocked',
    );
  }

  // Тихое обновление сессии при истёкшем access-токене (одна попытка)
  if (
    response.status === 401 &&
    !_retried &&
    !path.startsWith('/auth/login') &&
    !path.startsWith('/auth/register') &&
    !path.startsWith('/auth/refresh')
  ) {
    const refreshed = await tryRefresh();
    if (refreshed) {
      return request<T>(method, path, { ...options, _retried: true });
    }
  }

  if (!response.ok) {
    const detail =
      (data as { detail?: string } | null)?.detail ??
      (response.status >= 500
        ? 'Внутренняя ошибка сервера. Попробуйте позже.'
        : 'Запрос не выполнен. Попробуйте ещё раз.');
    throw new ApiError(detail, response.status, code);
  }

  return data as T;
}

export const api = {
  get: <T>(path: string, options?: RequestOptions) =>
    request<T>('GET', path, options),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>('POST', path, { ...options, body }),
  put: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>('PUT', path, { ...options, body }),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>('PATCH', path, { ...options, body }),
  delete: <T>(path: string, options?: RequestOptions) =>
    request<T>('DELETE', path, options),

  /** Запрос, возвращающий бинарный ответ (например, PDF-экспорт). */
  async requestBlob(path: string, method: 'GET' | 'POST' = 'GET'): Promise<Blob> {
    await ensureCsrf();
    const response = await fetch(`${API_BASE}${path}`, {
      method,
      credentials: 'include',
      headers: { 'X-CSRF-Token': getCookie('sa_csrf') ?? '' },
    });
    if (!response.ok) {
      let detail = 'Не удалось получить файл.';
      try {
        const data = (await response.json()) as { detail?: string };
        if (data?.detail) detail = data.detail;
      } catch {
        /* не JSON — оставляем общее сообщение */
      }
      throw new ApiError(detail, response.status);
    }
    return await response.blob();
  },
};
