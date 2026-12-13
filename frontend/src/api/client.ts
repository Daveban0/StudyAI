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

/**
 * Резервный режим авторизации без cookie.
 *
 * Cookie — основной способ (HttpOnly JWT + CSRF). Но во встроенных окнах
 * (iframe-превью) браузеры блокируют сторонние cookie, и тогда сессия
 * не сохраняется. Поэтому клиент всегда просит токены в теле ответа
 * (`X-Auth-Mode: bearer`) и хранит их в sessionStorage: такой токен
 * передаётся в `Authorization: Bearer`, а CSRF не нужен, потому что
 * заголовок нельзя выставить cross-site формой.
 */
const TOKEN_KEY = 'sa_access';
const REFRESH_KEY = 'sa_refresh';

let accessToken: string | null = null;
let refreshToken: string | null = null;

/**
 * Хранилища перебираются от самого долговечного:
 * localStorage → sessionStorage → память процесса (переменные выше).
 * В iframe браузер иногда запрещает оба Storage-объекта, тогда сессия
 * живёт до перезагрузки страницы, но не ломает текущую работу.
 */
function storages(): Storage[] {
  const list: Storage[] = [];
  try {
    if (window.localStorage) list.push(window.localStorage);
  } catch {
    /* Storage запрещён политикой браузера */
  }
  try {
    if (window.sessionStorage) list.push(window.sessionStorage);
  } catch {
    /* см. выше */
  }
  return list;
}

/**
 * Проверка, что браузер действительно разрешает запись в Storage.
 * В iframe с жёсткой изоляцией оба Storage бросают исключение.
 */
function storageWorks(): boolean {
  const store = storages()[0];
  if (!store) return false;
  try {
    const probe = '__sa_probe__';
    store.setItem(probe, '1');
    store.removeItem(probe);
    return true;
  } catch {
    return false;
  }
}

/**
 * Крайний случай: Storage недоступен (встроенное окно, приватный режим).
 * Тогда токен живёт в URL-фрагменте (`#access=…`) — он сохраняется при
 * перезагрузке страницы и не уходит на сервер (фрагмент не передаётся в HTTP).
 * Компромисс осознанный: это резерв для превью, основной путь — Storage/cookie.
 */
function readHashTokens(): { access: string | null; refresh: string | null } {
  try {
    const params = new URLSearchParams(window.location.hash.replace(/^#/, ''));
    return { access: params.get('access'), refresh: params.get('refresh') };
  } catch {
    return { access: null, refresh: null };
  }
}

function writeHashTokens(access: string | null, refresh: string | null): void {
  try {
    const params = new URLSearchParams(window.location.hash.replace(/^#/, ''));
    if (access) params.set('access', access);
    else params.delete('access');
    if (refresh) params.set('refresh', refresh);
    else params.delete('refresh');
    const hash = params.toString();
    const { pathname, search } = window.location;
    window.history.replaceState(null, '', `${pathname}${search}${hash ? `#${hash}` : ''}`);
  } catch {
    /* история недоступна — токен останется в памяти */
  }
}

function readStore(key: string): string | null {
  for (const store of storages()) {
    try {
      const value = store.getItem(key);
      if (value) return value;
    } catch {
      /* игнорируем и пробуем следующее хранилище */
    }
  }
  const hash = readHashTokens();
  return key === TOKEN_KEY ? hash.access : hash.refresh;
}

function writeStore(key: string, value: string | null): void {
  for (const store of storages()) {
    try {
      if (value) store.setItem(key, value);
      else store.removeItem(key);
    } catch {
      /* переполнение/запрет — пробуем следующее хранилище */
    }
  }
  if (!storageWorks()) {
    const current = readHashTokens();
    writeHashTokens(
      key === TOKEN_KEY ? value : current.access,
      key === REFRESH_KEY ? value : current.refresh,
    );
  }
}

/** Сохранить пару токенов (после входа/регистрации/refresh). */
export function setAuthTokens(access: string | null, refresh: string | null): void {
  accessToken = access;
  refreshToken = refresh;
  writeStore(TOKEN_KEY, access);
  writeStore(REFRESH_KEY, refresh);
}

/** Загрузить ранее сохранённые токены (вызывается один раз при старте). */
export function loadAuthTokens(): void {
  accessToken = readStore(TOKEN_KEY);
  refreshToken = readStore(REFRESH_KEY);
  // Если токены пришли из URL-фрагмента, а Storage уже доступен —
  // переносим их в хранилище и убираем из адресной строки.
  const hash = readHashTokens();
  if ((hash.access || hash.refresh) && storageWorks()) {
    if (accessToken) writeStore(TOKEN_KEY, accessToken);
    if (refreshToken) writeStore(REFRESH_KEY, refreshToken);
    writeHashTokens(null, null);
  }
}

export function hasAuthToken(): boolean {
  return Boolean(accessToken);
}

export function clearAuthTokens(): void {
  setAuthTokens(null, null);
}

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
        'Content-Type': 'application/json',
        'X-CSRF-Token': getCookie('sa_csrf') ?? '',
        'X-Auth-Mode': 'bearer',
      },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!res.ok) return false;
    try {
      const data = (await res.json()) as {
        access_token?: string | null;
        refresh_token?: string | null;
      };
      if (data?.access_token) {
        setAuthTokens(data.access_token, data.refresh_token ?? refreshToken);
      }
    } catch {
      /* ответ без тела — сессия обновлена по cookie */
    }
    return true;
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
        // Резервный режим: токен в заголовке + отказ от CSRF-куки
        'X-Auth-Mode': 'bearer',
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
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
    if (refreshToken || getCookie('sa_csrf')) {
      const refreshed = await tryRefresh();
      if (refreshed) {
        return request<T>(method, path, { ...options, _retried: true });
      }
    }
    // Сессия окончательно потеряна: чистим токены и сообщаем приложению,
    // чтобы оно вернуло пользователя на форму входа, а не оставляло
    // «мёртвую» страницу с ошибкой.
    clearAuthTokens();
    window.dispatchEvent(new Event('sa:unauthorized'));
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
