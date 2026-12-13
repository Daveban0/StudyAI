import { FormEvent, useEffect, useRef, useState } from 'react';
import { api, ApiError } from '../../api/client';
import { streamApi, StreamEvent } from '../../api/stream';
import MarkdownView from '../../components/MarkdownView';
import { SUBJECTS } from '../../utils/subjects';

const MAX_BYTES = 10 * 1024 * 1024;
const ACCEPT = '.jpg,.jpeg,.png,.webp,.pdf,.txt,.md';

interface VisionStatus {
  configured: boolean;
  message: string;
}

function humanSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} Б`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} КБ`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} МБ`;
}

function isImage(name: string): boolean {
  return /\.(jpe?g|png|webp)$/i.test(name);
}

/**
 * «Решить по фото / файлу»: drag-and-drop, выбор файла, камера,
 * превью, прогресс и потоковое решение ИИ.
 */
export default function SolvePage() {
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [subject, setSubject] = useState('');
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [result, setResult] = useState('');
  const [streaming, setStreaming] = useState(false);
  const [vision, setVision] = useState<VisionStatus | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const cameraRef = useRef<HTMLInputElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const status = await api.get<VisionStatus>('/uploads/vision-status');
        if (!cancelled) setVision(status);
      } catch {
        /* статус не критичен — просто не показываем предупреждение */
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const pickFile = (f: File | null | undefined) => {
    setError(null);
    setInfo(null);
    if (!f) return;
    if (f.size > MAX_BYTES) {
      setError('Файл слишком большой — максимум 10 МБ.');
      return;
    }
    if (!/\.(jpe?g|png|webp|pdf|txt|md)$/i.test(f.name)) {
      setError('Поддерживаются JPG, PNG, WEBP, PDF, TXT и MD.');
      return;
    }
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setFile(f);
    setPreviewUrl(isImage(f.name) ? URL.createObjectURL(f) : null);
    setResult('');
  };

  const solve = async (e: FormEvent) => {
    e.preventDefault();
    if (!file || streaming) return;
    if (isImage(file.name) && vision && !vision.configured) {
      setError('Разбор фото не настроен администратором. Загрузите PDF, TXT или MD.');
      return;
    }

    setError(null);
    setInfo(null);
    setResult('');
    setStreaming(true);

    const formData = new FormData();
    formData.append('file', file);
    if (subject) formData.append('subject', subject);

    const controller = new AbortController();
    abortRef.current = controller;

    let acc = '';
    try {
      await streamApi.postForm('/uploads/solve', formData, {
        signal: controller.signal,
        onEvent: (event: StreamEvent) => {
          if (event.type === 'delta' && event.text) {
            acc += event.text;
            setResult(acc);
          } else if (event.type === 'math_warning' && event.detail) {
            setInfo(`🧮 ${event.detail}`);
          } else if (event.type === 'error') {
            setError(event.detail || 'Ошибка при обработке задания.');
          } else if (event.type === 'done' && event.message?.content) {
            acc = event.message.content;
            setResult(acc);
          }
        },
      });
    } catch (err) {
      if ((err as Error).name === 'AbortError') {
        setInfo('Обработка остановлена.');
      } else {
        setError(
          err instanceof ApiError ? err.message : 'Не удалось обработать файл.',
        );
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  };

  const reset = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setFile(null);
    setPreviewUrl(null);
    setResult('');
    setError(null);
    setInfo(null);
  };

  const imageBlocked = Boolean(file && isImage(file.name) && vision && !vision.configured);

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
      <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
        📸 Решить по фото / файлу
      </h1>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
        Загрузите фотографию задания, PDF или текстовый файл — ИИ определит
        предмет, выпишет условие и покажет пошаговое решение.
      </p>

      {vision && !vision.configured && (
        <div
          role="status"
          className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200"
        >
          ⚠️ {vision.message}
        </div>
      )}

      <form onSubmit={solve} className="mt-6">
        {/* Зона загрузки */}
        {!file && (
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              pickFile(e.dataTransfer.files?.[0]);
            }}
            className={`rounded-2xl border-2 border-dashed px-6 py-12 text-center transition-colors ${
              dragOver
                ? 'border-brand-500 bg-brand-50 dark:border-brand-400 dark:bg-brand-950'
                : 'border-slate-300 bg-white dark:border-slate-700 dark:bg-slate-900'
            }`}
          >
            <div className="text-5xl" aria-hidden="true">
              📄
            </div>
            <p className="mt-3 font-medium text-slate-900 dark:text-white">
              Перетащите файл сюда
            </p>
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
              JPG, PNG, WEBP, PDF, TXT, MD · до 10 МБ
            </p>
            <div className="mt-4 flex flex-col items-center justify-center gap-2 sm:flex-row">
              <button
                type="button"
                className="btn-primary"
                onClick={() => inputRef.current?.click()}
              >
                Выбрать файл
              </button>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => cameraRef.current?.click()}
              >
                📷 Снять фото
              </button>
            </div>
            <input
              ref={inputRef}
              type="file"
              accept={ACCEPT}
              className="hidden"
              aria-label="Выбрать файл задания"
              onChange={(e) => pickFile(e.target.files?.[0])}
            />
            <input
              ref={cameraRef}
              type="file"
              accept="image/*"
              capture="environment"
              className="hidden"
              aria-label="Снять фото задания"
              onChange={(e) => pickFile(e.target.files?.[0])}
            />
          </div>
        )}

        {/* Превью и настройки */}
        {file && (
          <div className="card">
            <div className="flex flex-col gap-4 sm:flex-row">
              {previewUrl ? (
                <img
                  src={previewUrl}
                  alt={`Превью: ${file.name}`}
                  className="max-h-56 w-full rounded-lg border border-slate-200 object-contain dark:border-slate-700"
                />
              ) : (
                <div className="flex h-32 w-32 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-4xl dark:bg-slate-800" aria-hidden="true">
                  📑
                </div>
              )}
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium text-slate-900 dark:text-white">
                  {file.name}
                </p>
                <p className="text-sm text-slate-500 dark:text-slate-400">
                  {humanSize(file.size)}
                </p>
                <div className="mt-3">
                  <label htmlFor="solve-subject" className="label">
                    Предмет (необязательно)
                  </label>
                  <select
                    id="solve-subject"
                    className="input capitalize"
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                  >
                    <option value="">Определить автоматически</option>
                    {SUBJECTS.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </div>
                <button
                  type="button"
                  onClick={reset}
                  className="mt-3 text-sm text-slate-500 underline hover:text-slate-700 dark:text-slate-400"
                >
                  Выбрать другой файл
                </button>
              </div>
            </div>

            {imageBlocked && (
              <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200">
                ⚠️ Разбор фото не настроен — выберите PDF, TXT или MD.
              </p>
            )}

            {error && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
              >
                {error}
              </div>
            )}
            {info && (
              <div
                role="status"
                className="mt-3 rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-sm text-sky-800 dark:border-sky-900 dark:bg-sky-950 dark:text-sky-300"
              >
                {info}
              </div>
            )}

            <div className="mt-4 flex gap-2">
              {streaming ? (
                <button
                  type="button"
                  onClick={() => abortRef.current?.abort()}
                  className="btn bg-red-600 text-white hover:bg-red-700"
                >
                  ⏹ Остановить
                </button>
              ) : (
                <button
                  type="submit"
                  className="btn-primary"
                  disabled={imageBlocked}
                >
                  Решить задание
                </button>
              )}
            </div>

            {/* Индикатор прогресса */}
            {streaming && (
              <div
                role="progressbar"
                aria-label="Обрабатываем задание"
                className="mt-4 h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800"
              >
                <div className="h-full w-1/3 animate-pulse rounded-full bg-brand-500" />
              </div>
            )}
          </div>
        )}
      </form>

      {/* Результат */}
      {(result || (error && streaming)) && (
        <section className="card mt-6" aria-labelledby="solve-result">
          <div className="flex items-center justify-between gap-2">
            <h2 id="solve-result" className="text-lg font-semibold text-slate-900 dark:text-white">
              Решение
            </h2>
            <button
              type="button"
              onClick={() => void navigator.clipboard?.writeText(result)}
              className="btn-secondary"
            >
              📋 Скопировать
            </button>
          </div>
          <div className="mt-3">
            <MarkdownView content={result || '_Генерация…_'} />
          </div>
        </section>
      )}

      {!file && !result && (
        <p className="mt-6 text-center text-xs text-slate-500 dark:text-slate-400">
          ⚠️ Файлы обрабатываются временно и не сохраняются на сервере; запросы
          передаются подключённому внешнему ИИ-сервису.
        </p>
      )}
    </div>
  );
}
