/**
 * Потоковая отправка сообщений чата (SSE через fetch POST).
 * Поддерживает «Остановить генерацию» через AbortSignal.
 */
import { ApiError, ensureCsrf, getCookie } from './client';

const API_BASE = '/api/v1';

export interface StreamEvent {
  type: 'delta' | 'done' | 'error' | 'math_warning';
  text?: string;
  detail?: string;
  message?: { id: number; content: string; model_name: string | null };
}

export interface StreamHandlers {
  onEvent: (event: StreamEvent) => void;
  signal?: AbortSignal;
}

/** Извлекает завершённые SSE-события из буфера (чистая функция — для тестов). */
export function extractSseEvents(buffer: string): {
  events: StreamEvent[];
  rest: string;
} {
  const events: StreamEvent[] = [];
  let rest = buffer;
  let idx: number;
  while ((idx = rest.indexOf('\n\n')) !== -1) {
    const block = rest.slice(0, idx);
    rest = rest.slice(idx + 2);
    for (const line of block.split('\n')) {
      if (!line.startsWith('data:')) continue;
      const raw = line.slice(5).trim();
      if (!raw) continue;
      try {
        events.push(JSON.parse(raw) as StreamEvent);
      } catch {
        /* игнорируем битые фрагменты */
      }
    }
  }
  return { events, rest };
}

async function postStream(
  path: string,
  body: unknown,
  handlers: StreamHandlers,
  retried = false,
): Promise<void> {
  await ensureCsrf();
  const isFormData = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: 'POST',
      credentials: 'include',
      headers: {
        // Для FormData Content-Type ставит сам браузер (с boundary)
        ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
        'X-CSRF-Token': getCookie('sa_csrf') ?? '',
      },
      body: isFormData ? (body as FormData) : JSON.stringify(body),
      signal: handlers.signal,
    });
  } catch (err) {
    if ((err as Error).name === 'AbortError') throw err;
    throw new ApiError(
      'Не удалось связаться с сервером. Проверьте подключение.',
      0,
      'network_error',
    );
  }

  if (response.status === 401 && !retried) {
    // тихое обновление сессии и повтор
    try {
      const refreshRes = await fetch(`${API_BASE}/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'X-CSRF-Token': getCookie('sa_csrf') ?? '' },
      });
      if (refreshRes.ok) {
        return postStream(path, body, handlers, true);
      }
    } catch {
      /* падаем в общий обработчик ниже */
    }
  }

  if (!response.ok || !response.body) {
    let detail = 'Не удалось отправить сообщение.';
    try {
      const data = await response.json();
      if (data?.detail) detail = data.detail;
    } catch {
      /* не-JSON ответ */
    }
    throw new ApiError(detail, response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const { events, rest } = extractSseEvents(buffer);
    buffer = rest;
    for (const event of events) {
      handlers.onEvent(event);
    }
  }
  // хвост буфера (на случай отсутствия завершающего \n\n)
  if (buffer.trim()) {
    const { events } = extractSseEvents(buffer + '\n\n');
    for (const event of events) {
      handlers.onEvent(event);
    }
  }
}

export const streamApi = {
  post: (path: string, body: unknown, handlers: StreamHandlers) =>
    postStream(path, body, handlers),
  /** multipart/form-data (загрузка файлов) */
  postForm: (path: string, formData: FormData, handlers: StreamHandlers) =>
    postStream(path, formData, handlers),
};
