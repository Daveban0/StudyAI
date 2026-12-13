/**
 * Утилитарный API-клиент Study AI.
 *
 * - все запросы идут на backend (`/api/v1/...`) с credentials: 'include'
 *   (HttpOnly-cookie с JWT);
 * - API-ключи ИИ НИКОГДА не передаются на frontend;
 * - единый формат ошибок: { detail: string, code?: string }.
 *
 * Этап 3: сюда добавится CSRF-заголовок (X-CSRF-Token) и ротация refresh-токена.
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
}

async function request<T>(
  method: string,
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const { body, signal, headers = {} } = options;

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      credentials: 'include',
      headers: {
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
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

  if (!response.ok) {
    const detail =
      (data as { detail?: string } | null)?.detail ??
      (response.status >= 500
        ? 'Внутренняя ошибка сервера. Попробуйте позже.'
        : 'Запрос не выполнен. Попробуйте ещё раз.');
    const code = (data as { code?: string } | null)?.code;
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
};
