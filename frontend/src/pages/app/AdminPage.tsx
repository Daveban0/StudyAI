import { FormEvent, useCallback, useEffect, useState } from 'react';
import { api, ApiError } from '../../api/client';

type Tab = 'overview' | 'ai' | 'limits' | 'users' | 'announcements';
type Scope = 'chat' | 'vision';

interface AiSettings {
  scope: Scope;
  use_env: boolean;
  provider: string;
  base_url: string;
  model: string;
  api_key_configured: boolean;
  api_key_masked: string | null;
  timeout: number;
  temperature: number;
  max_tokens: number;
  extra_headers: Record<string, string>;
  updated_at: string | null;
  source: 'db' | 'env';
  env: Record<string, string | number | boolean>;
}

interface ConnectResult {
  ok: boolean;
  provider: string;
  provider_label: string;
  model: string;
  base_url: string;
  latency_ms: number;
  error: string | null;
  settings: AiSettings;
}

interface TestResult {
  ok: boolean;
  provider: string;
  model: string;
  latency_ms: number;
  reply_preview: string;
  error: string | null;
}

interface Limits {
  ai_daily_limit: number;
  ai_hourly_limit: number;
  auth_rate_limit: number;
  updated_at?: string | null;
}

interface AdminUser {
  id: number;
  email: string;
  name: string;
  role: string;
  is_blocked: boolean;
  is_onboarded: boolean;
  created_at: string | null;
  last_login_at: string | null;
}

interface UsersPage {
  items: AdminUser[];
  total: number;
  page: number;
  page_size: number;
}

interface Announcement {
  id: number;
  title: string;
  body: string;
  link: string | null;
  is_active: boolean;
  created_at: string | null;
  delivered_to: number;
}

interface Overview {
  users_total: number;
  users_active_30d: number;
  users_blocked: number;
  ai_requests_today: number;
  tests_today: number;
  notes_total: number;
  database: string;
  redis: string;
  scheduler_running: boolean;
  ai_chat_configured: boolean;
  ai_vision_configured: boolean;
  recent_errors: { level: string; error_type: string; message: string; path: string; created_at: string }[];
}

const PROVIDERS = [
  { value: 'openai_compatible', label: 'openai_compatible (OpenAI, Groq, OpenRouter, DeepSeek, Mistral)' },
  { value: 'gemini', label: 'gemini (Google AI Studio)' },
  { value: 'anthropic', label: 'anthropic (Claude)' },
];

const TABS: { id: Tab; label: string }[] = [
  { id: 'overview', label: 'Обзор' },
  { id: 'ai', label: 'ИИ-провайдер' },
  { id: 'limits', label: 'Лимиты' },
  { id: 'users', label: 'Пользователи' },
  { id: 'announcements', label: 'Объявления' },
];

function errorText(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

/** Админ-панель: ИИ, лимиты, пользователи, объявления, состояние системы. */
export default function AdminPage() {
  const [tab, setTab] = useState<Tab>('overview');
  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <h1 className="text-2xl font-bold text-slate-900 dark:text-white">🛡️ Админ-панель</h1>
      <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
        Настройки применяются сразу. API-ключи хранятся зашифрованными и показываются только маской.
      </p>

      <div role="tablist" aria-label="Разделы админки" className="mt-5 flex flex-wrap gap-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
              tab === t.id
                ? 'bg-brand-600 text-white'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="mt-5">
        {tab === 'overview' && <OverviewTab />}
        {tab === 'ai' && <AiTab />}
        {tab === 'limits' && <LimitsTab />}
        {tab === 'users' && <UsersTab />}
        {tab === 'announcements' && <AnnouncementsTab />}
      </div>
    </div>
  );
}

/* ----------------------------- Обзор ----------------------------- */
function OverviewTab() {
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await api.get<Overview>('/admin/overview'));
      setError(null);
    } catch (err) {
      setError(errorText(err, 'Не удалось загрузить обзор.'));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (error) return <ErrorBox text={error} onRetry={() => void load()} />;
  if (!data) return <p className="text-slate-500">Загрузка…</p>;

  const metrics = [
    { label: 'Пользователей', value: data.users_total },
    { label: 'Активны за 30 дней', value: data.users_active_30d },
    { label: 'Заблокировано', value: data.users_blocked },
    { label: 'ИИ-запросов сегодня', value: data.ai_requests_today },
    { label: 'Тестов сегодня', value: data.tests_today },
    { label: 'Конспектов', value: data.notes_total },
  ];

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {metrics.map((m) => (
          <div key={m.label} className="card">
            <p className="text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400">{m.label}</p>
            <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">{m.value}</p>
          </div>
        ))}
      </div>

      <div className="card space-y-2 text-sm">
        <StatusRow label="PostgreSQL" ok={data.database === 'ok'} />
        <StatusRow label="Redis" ok={data.redis === 'ok'} />
        <StatusRow label="Планировщик напоминаний" ok={data.scheduler_running} />
        <StatusRow label="ИИ для чата настроен" ok={data.ai_chat_configured} />
        <StatusRow label="ИИ для фото (vision) настроен" ok={data.ai_vision_configured} />
      </div>

      <div className="card">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Последние ошибки</h2>
        {data.recent_errors.length === 0 ? (
          <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">Ошибок нет.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {data.recent_errors.map((e, i) => (
              <li key={`${e.created_at}-${i}`} className="rounded-lg bg-red-50 px-3 py-2 dark:bg-red-950/40">
                <p className="font-mono text-xs text-red-700 dark:text-red-300">
                  {e.level} · {e.error_type} {e.path && `· ${e.path}`}
                </p>
                <p className="text-slate-700 dark:text-slate-300">{e.message}</p>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function StatusRow({ label, ok }: { label: string; ok: boolean }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-slate-600 dark:text-slate-300">{label}</span>
      <span className={ok ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-600 dark:text-red-400'}>
        {ok ? '✓ ok' : '✕ ошибка'}
      </span>
    </div>
  );
}

function ErrorBox({ text, onRetry }: { text: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300">
      {text}
      {onRetry && (
        <button type="button" className="ml-2 underline" onClick={onRetry}>
          Повторить
        </button>
      )}
    </div>
  );
}

/* --------------------------- ИИ-провайдер --------------------------- */
interface AiForm {
  provider: string;
  base_url: string;
  model: string;
  api_key: string;
  timeout: string;
  temperature: string;
  max_tokens: string;
  headers: string;
}

function toForm(s: AiSettings): AiForm {
  return {
    provider: s.provider,
    base_url: s.base_url,
    model: s.model,
    api_key: '',
    timeout: String(s.timeout),
    temperature: String(s.temperature),
    max_tokens: String(s.max_tokens),
    headers: Object.keys(s.extra_headers).length
      ? JSON.stringify(s.extra_headers, null, 2)
      : '',
  };
}

function parseHeaders(raw: string): Record<string, string> {
  const text = raw.trim();
  if (!text) return {};
  const parsed: unknown = JSON.parse(text);
  if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
    throw new Error('Дополнительные заголовки должны быть JSON-объектом.');
  }
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(parsed as Record<string, unknown>)) {
    out[k] = String(v);
  }
  return out;
}

const PROVIDER_LABELS: Record<string, string> = {
  openai_compatible: 'OpenAI-совместимый (OpenAI, Groq, OpenRouter, DeepSeek…)',
  gemini: 'Google Gemini',
  anthropic: 'Anthropic Claude',
};

function AiTab() {
  const [scope, setScope] = useState<Scope>('chat');
  const [settings, setSettings] = useState<AiSettings | null>(null);
  const [form, setForm] = useState<AiForm | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [test, setTest] = useState<TestResult | null>(null);
  const [mainKey, setMainKey] = useState('');
  const [mainBaseUrl, setMainBaseUrl] = useState('');
  const [mainModel, setMainModel] = useState('');
  const [connecting, setConnecting] = useState(false);
  const [connectResult, setConnectResult] = useState<ConnectResult | null>(null);

  const load = useCallback(async () => {
    setError(null);
    setTest(null);
    try {
      const data = await api.get<AiSettings>(`/admin/ai-settings/${scope}`);
      setSettings(data);
      setForm(toForm(data));
    } catch (err) {
      setError(errorText(err, 'Не удалось загрузить настройки ИИ.'));
    }
  }, [scope]);

  useEffect(() => {
    void load();
  }, [load]);

  if (error && !settings) return <ErrorBox text={error} onRetry={() => void load()} />;
  if (!settings || !form) return <p className="text-slate-500">Загрузка…</p>;

  const buildPayload = (): Record<string, unknown> => ({
    provider: form.provider,
    base_url: form.base_url.trim(),
    model: form.model.trim(),
    api_key: form.api_key.trim() ? form.api_key.trim() : null,
    timeout: Number(form.timeout) || 60,
    temperature: Number(form.temperature) >= 0 ? Number(form.temperature) : 0.7,
    max_tokens: Number(form.max_tokens) || 2048,
    extra_headers: parseHeaders(form.headers),
  });

  const connectByKey = async (e: FormEvent) => {
    e.preventDefault();
    if (connecting) return;
    const key = mainKey.trim();
    if (!key) {
      setError('Вставьте API-ключ провайдера.');
      return;
    }
    setConnecting(true);
    setError(null);
    setNotice(null);
    setConnectResult(null);
    try {
      const payload: Record<string, string> = { api_key: key };
      if (mainBaseUrl.trim()) payload.base_url = mainBaseUrl.trim();
      if (mainModel.trim()) payload.model = mainModel.trim();
      const data = await api.post<ConnectResult>(
        '/admin/ai-settings/chat/connect',
        payload,
      );
      setConnectResult(data);
      if (data.ok) {
        setMainKey('');
        setSettings(data.settings);
        setForm(toForm(data.settings));
        setNotice(
          `Готово: ${data.provider_label} · ${data.model}. Ключ сохранён зашифрованным.`,
        );
      }
    } catch (err) {
      setError(errorText(err, 'Не удалось подключить ключ.'));
    } finally {
      setConnecting(false);
    }
  };

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (saving) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const payload = buildPayload();
      const data = await api.put<AiSettings>(`/admin/ai-settings/${scope}`, payload);
      setSettings(data);
      setForm(toForm(data));
      setNotice('Настройки сохранены. Они имеют приоритет над .env.');
    } catch (err) {
      setError(err instanceof SyntaxError ? err.message : errorText(err, 'Не удалось сохранить настройки.'));
    } finally {
      setSaving(false);
    }
  };

  const runTest = async () => {
    if (testing) return;
    setTesting(true);
    setTest(null);
    setError(null);
    try {
      const payload = buildPayload();
      // Пустой ключ — проверяем сохранённый в БД/.env
      if (!form.api_key.trim()) delete payload.api_key;
      const result = await api.post<TestResult>(`/admin/ai-settings/${scope}/test`, payload);
      setTest(result);
    } catch (err) {
      setError(errorText(err, 'Не удалось выполнить проверку.'));
    } finally {
      setTesting(false);
    }
  };

  const reset = async () => {
    if (!window.confirm('Сбросить настройки к значениям из .env?')) return;
    setError(null);
    try {
      const data = await api.post<AiSettings>(`/admin/ai-settings/${scope}/reset`);
      setSettings(data);
      setForm(toForm(data));
      setNotice('Настройки сброшены к .env.');
    } catch (err) {
      setError(errorText(err, 'Не удалось сбросить настройки.'));
    }
  };

  return (
    <div className="space-y-4">
      {error && <ErrorBox text={error} />}
      {notice && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300">
          {notice}
        </div>
      )}

      {/* Главное: один ключ — всё остальное определится само */}
      <div className="card space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold">Подключение ИИ</h3>
          <span
            className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
              settings.api_key_configured
                ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300'
                : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
            }`}
          >
            {settings.api_key_configured ? 'ключ подключён' : 'ключ не задан'}
          </span>
        </div>

        <p className="text-sm text-slate-600 dark:text-slate-300">
          Провайдер: <strong>{PROVIDER_LABELS[settings.provider] ?? settings.provider}</strong>
          {' · '}модель: <strong>{settings.model || '—'}</strong>
          {settings.api_key_configured && settings.api_key_masked && (
            <>
              {' · '}ключ: <span className="font-mono text-xs">{settings.api_key_masked}</span>
            </>
          )}
        </p>

        <form onSubmit={(e) => void connectByKey(e)} className="space-y-2">
          <label htmlFor="ai-key" className="label">API-ключ</label>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              id="ai-key"
              type="password"
              autoComplete="new-password"
              className="input flex-1"
              value={mainKey}
              onChange={(e) => setMainKey(e.target.value)}
              placeholder="Вставьте ключ — остальное настроится само"
            />
            <button type="submit" className="btn-primary sm:w-auto" disabled={connecting}>
              {connecting ? 'Проверяем ключ…' : 'Подключить'}
            </button>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Подходят ключи Arena API (arena-…), Gemini (AIza…), Groq (gsk_…),
            OpenRouter (sk-or-…), OpenAI (sk-…), Anthropic (sk-ant-…), xAI (xai-…).
            Провайдер, адрес и модели для текста и фото определяются автоматически —
            выбирать ничего не нужно. Ключ хранится в БД зашифрованным.
          </p>

          <details className="rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-800">
            <summary className="cursor-pointer text-xs font-medium text-slate-600 dark:text-slate-300">
              Arena API или свой шлюз: адрес и модель (необязательно)
            </summary>
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              <div>
                <label htmlFor="ai-key-base" className="label">Адрес API (base URL)</label>
                <input
                  id="ai-key-base"
                  className="input"
                  value={mainBaseUrl}
                  onChange={(e) => setMainBaseUrl(e.target.value)}
                  placeholder="https://api.arena.ai/v1"
                />
              </div>
              <div>
                <label htmlFor="ai-key-model" className="label">Модель (необязательно)</label>
                <input
                  id="ai-key-model"
                  className="input"
                  value={mainModel}
                  onChange={(e) => setMainModel(e.target.value)}
                  placeholder="подберётся автоматически"
                />
              </div>
            </div>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Нужно только для Arena API с нестандартным адресом и для своих
              OpenAI-совместимых шлюзов. Адрес подставляется из ARENA_BASE_URL.
            </p>
          </details>
        </form>

        {connectResult && (
          <div
            role="status"
            className={`rounded-lg border px-3 py-2 text-sm ${
              connectResult.ok
                ? 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300'
                : 'border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300'
            }`}
          >
            {connectResult.ok ? (
              <>
                ✓ Подключено: {connectResult.provider_label} · {connectResult.model}
                {' '}({connectResult.latency_ms} мс)
              </>
            ) : (
              <>
                ✕ Ключ не принят. {connectResult.error}
                {' '}Проверьте, что ключ действует и у аккаунта есть доступ к модели.
              </>
            )}
          </div>
        )}
      </div>

      {/* Ручная настройка — для нестандартных провайдеров */}
      <details className="card">
        <summary className="cursor-pointer text-sm font-medium">
          Расширенные настройки (провайдер, адрес API, модель)
        </summary>

        <div className="mt-3 flex gap-2">
          {(['chat', 'vision'] as Scope[]).map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => setScope(s)}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
                scope === s
                  ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900'
                  : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
              }`}
            >
              {s === 'chat' ? 'Текстовая модель (chat)' : 'Модель для фото (vision)'}
            </button>
          ))}
        </div>

        <div className="mt-3 text-xs text-slate-500 dark:text-slate-400">
          Источник настроек:{' '}
          <strong>{settings.source === 'db' ? 'база данных (админка)' : '.env'}</strong>
          {settings.use_env && (
            <>
              {' '}· из .env: провайдер {String(settings.env.provider)}, модель{' '}
              {String(settings.env.model) || '—'}
            </>
          )}
        </div>

        <form onSubmit={save} className="mt-3 space-y-3">
          <div>
            <label htmlFor="ai-provider" className="label">Провайдер</label>
            <select
              id="ai-provider"
              className="input"
              value={form.provider}
              onChange={(e) => setForm({ ...form, provider: e.target.value })}
            >
              {PROVIDERS.map((p) => (
                <option key={p.value} value={p.value}>{p.label}</option>
              ))}
            </select>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="ai-base" className="label">Base URL</label>
              <input
                id="ai-base"
                className="input"
                value={form.base_url}
                onChange={(e) => setForm({ ...form, base_url: e.target.value })}
                placeholder="https://api.groq.com/openai/v1"
              />
            </div>
            <div>
              <label htmlFor="ai-model" className="label">Модель</label>
              <input
                id="ai-model"
                className="input"
                value={form.model}
                onChange={(e) => setForm({ ...form, model: e.target.value })}
                placeholder="llama-3.3-70b-versatile"
              />
            </div>
          </div>
          <div>
            <label htmlFor="ai-key-manual" className="label">Ключ (вручную)</label>
            <input
              id="ai-key-manual"
              type="password"
              autoComplete="new-password"
              className="input"
              value={form.api_key}
              onChange={(e) => setForm({ ...form, api_key: e.target.value })}
              placeholder={settings.api_key_configured ? 'Оставьте пустым, чтобы не менять' : 'Вставьте ключ'}
            />
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label htmlFor="ai-timeout" className="label">Таймаут, сек</label>
              <input
                id="ai-timeout"
                type="number"
                min={1}
                max={300}
                className="input"
                value={form.timeout}
                onChange={(e) => setForm({ ...form, timeout: e.target.value })}
              />
            </div>
            <div>
              <label htmlFor="ai-temp" className="label">Температура</label>
              <input
                id="ai-temp"
                type="number"
                min={0}
                max={2}
                step="0.1"
                className="input"
                value={form.temperature}
                onChange={(e) => setForm({ ...form, temperature: e.target.value })}
              />
            </div>
            <div>
              <label htmlFor="ai-max" className="label">Max tokens</label>
              <input
                id="ai-max"
                type="number"
                min={1}
                className="input"
                value={form.max_tokens}
                onChange={(e) => setForm({ ...form, max_tokens: e.target.value })}
              />
            </div>
          </div>
          <div>
            <label htmlFor="ai-headers" className="label">Доп. заголовки (JSON, необязательно)</label>
            <textarea
              id="ai-headers"
              className="input min-h-[4rem] font-mono text-xs"
              value={form.headers}
              onChange={(e) => setForm({ ...form, headers: e.target.value })}
              placeholder={'{\n  "HTTP-Referer": "https://study.ai"\n}'}
            />
          </div>

          <div className="flex flex-wrap gap-2">
            <button type="submit" className="btn-primary" disabled={saving}>
              {saving ? 'Сохранение…' : 'Сохранить'}
            </button>
            <button type="button" className="btn-secondary" onClick={() => void runTest()} disabled={testing}>
              {testing ? 'Проверка…' : 'Проверить соединение'}
            </button>
            <button type="button" className="btn-secondary" onClick={() => void reset()}>
              Сбросить к .env
            </button>
          </div>
        </form>
      </details>

      {test && (
        <div
          role="status"
          className={`card text-sm ${
            test.ok
              ? 'border-emerald-200 dark:border-emerald-900'
              : 'border-red-200 dark:border-red-900'
          }`}
        >
          {test.ok ? (
            <>
              <p className="font-medium text-emerald-700 dark:text-emerald-300">
                ✓ Соединение работает ({test.latency_ms} мс)
              </p>
              <p className="mt-1 text-slate-600 dark:text-slate-300">
                {test.provider} · {test.model}
              </p>
              <p className="mt-1 whitespace-pre-wrap text-slate-700 dark:text-slate-300">
                Ответ: {test.reply_preview}
              </p>
            </>
          ) : (
            <>
              <p className="font-medium text-red-700 dark:text-red-300">✕ Ошибка соединения</p>
              <p className="mt-1 text-slate-700 dark:text-slate-300">{test.error}</p>
            </>
          )}
        </div>
      )}
    </div>
  );
}

/* ----------------------------- Лимиты ----------------------------- */
function LimitsTab() {
  const [form, setForm] = useState<Limits | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      setForm(await api.get<Limits>('/admin/limits'));
      setError(null);
    } catch (err) {
      setError(errorText(err, 'Не удалось загрузить лимиты.'));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (error && !form) return <ErrorBox text={error} onRetry={() => void load()} />;
  if (!form) return <p className="text-slate-500">Загрузка…</p>;

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const data = await api.put<Limits>('/admin/limits', {
        ai_daily_limit: form.ai_daily_limit,
        ai_hourly_limit: form.ai_hourly_limit,
        auth_rate_limit: form.auth_rate_limit,
      });
      setForm(data);
      setNotice('Лимиты обновлены и применяются ко всем пользователям.');
    } catch (err) {
      setError(errorText(err, 'Не удалось сохранить лимиты.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={save} className="card space-y-3">
      <p className="text-sm text-slate-500 dark:text-slate-400">
        Лимиты одинаковы для всех пользователей: платных тарифов в Study AI нет.
      </p>
      {error && <ErrorBox text={error} />}
      {notice && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300">
          {notice}
        </div>
      )}
      {[
        { key: 'ai_daily_limit', label: 'ИИ-запросов на пользователя в день' },
        { key: 'ai_hourly_limit', label: 'ИИ-запросов на пользователя в час' },
        { key: 'auth_rate_limit', label: 'Попыток входа/регистрации в минуту' },
      ].map((field) => (
        <div key={field.key}>
          <label htmlFor={`limit-${field.key}`} className="label">{field.label}</label>
          <input
            id={`limit-${field.key}`}
            type="number"
            min={1}
            className="input"
            value={form[field.key as keyof Limits] as number}
            onChange={(e) =>
              setForm({ ...form, [field.key]: Number(e.target.value) })
            }
          />
        </div>
      ))}
      <button type="submit" className="btn-primary" disabled={saving}>
        {saving ? 'Сохранение…' : 'Сохранить лимиты'}
      </button>
    </form>
  );
}

/* --------------------------- Пользователи --------------------------- */
function UsersTab() {
  const [data, setData] = useState<UsersPage | null>(null);
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      const params = new URLSearchParams({ page: String(page), page_size: '20' });
      if (query) params.set('search', query);
      setData(await api.get<UsersPage>(`/admin/users?${params.toString()}`));
      setError(null);
    } catch (err) {
      setError(errorText(err, 'Не удалось загрузить пользователей.'));
    }
  }, [page, query]);

  useEffect(() => {
    void load();
  }, [load]);

  const toggleBlock = async (user: AdminUser) => {
    setBusyId(user.id);
    setError(null);
    try {
      await api.post<AdminUser>(`/admin/users/${user.id}/block`, {
        is_blocked: !user.is_blocked,
      });
      await load();
    } catch (err) {
      setError(errorText(err, 'Не удалось изменить блокировку.'));
    } finally {
      setBusyId(null);
    }
  };

  const toggleRole = async (user: AdminUser) => {
    setBusyId(user.id);
    setError(null);
    try {
      await api.post<AdminUser>(`/admin/users/${user.id}/role`, {
        role: user.role === 'admin' ? 'user' : 'admin',
      });
      await load();
    } catch (err) {
      setError(errorText(err, 'Не удалось изменить роль.'));
    } finally {
      setBusyId(null);
    }
  };

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div className="space-y-4">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setQuery(search.trim());
        }}
        className="flex gap-2"
      >
        <input
          className="input"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Поиск по имени или email"
          aria-label="Поиск пользователей"
        />
        <button type="submit" className="btn-secondary shrink-0">Найти</button>
      </form>

      {error && <ErrorBox text={error} onRetry={() => void load()} />}
      {!data ? (
        <p className="text-slate-500">Загрузка…</p>
      ) : data.items.length === 0 ? (
        <p className="text-slate-500 dark:text-slate-400">Пользователи не найдены.</p>
      ) : (
        <>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Всего: {data.total} · страница {data.page} из {totalPages}
          </p>
          <ul className="space-y-2">
            {data.items.map((u) => (
              <li key={u.id} className="card">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-medium text-slate-900 dark:text-white">
                      {u.name}{' '}
                      {u.role === 'admin' && (
                        <span className="rounded-full bg-brand-100 px-2 py-0.5 text-xs text-brand-700 dark:bg-brand-950 dark:text-brand-300">
                          админ
                        </span>
                      )}
                      {u.is_blocked && (
                        <span className="ml-1 rounded-full bg-red-100 px-2 py-0.5 text-xs text-red-700 dark:bg-red-950 dark:text-red-300">
                          заблокирован
                        </span>
                      )}
                    </p>
                    <p className="text-sm text-slate-500 dark:text-slate-400">{u.email}</p>
                    <p className="text-xs text-slate-400 dark:text-slate-500">
                      Регистрация: {u.created_at ? new Date(u.created_at).toLocaleDateString('ru-RU') : '—'}
                      {' · '}
                      Вход: {u.last_login_at ? new Date(u.last_login_at).toLocaleDateString('ru-RU') : '—'}
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <button
                      type="button"
                      className="btn-secondary !px-2 !py-1 text-xs"
                      disabled={busyId === u.id}
                      onClick={() => void toggleRole(u)}
                    >
                      {u.role === 'admin' ? 'Снять админа' : 'Сделать админом'}
                    </button>
                    <button
                      type="button"
                      className="btn-secondary !px-2 !py-1 text-xs"
                      disabled={busyId === u.id}
                      onClick={() => void toggleBlock(u)}
                    >
                      {u.is_blocked ? 'Разблокировать' : 'Заблокировать'}
                    </button>
                  </div>
                </div>
              </li>
            ))}
          </ul>
          {totalPages > 1 && (
            <div className="flex items-center justify-center gap-3">
              <button
                type="button"
                className="btn-secondary"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                ← Назад
              </button>
              <span className="text-sm text-slate-500 dark:text-slate-400">
                {page} / {totalPages}
              </span>
              <button
                type="button"
                className="btn-secondary"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                Вперёд →
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

/* --------------------------- Объявления --------------------------- */
function AnnouncementsTab() {
  const [items, setItems] = useState<Announcement[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [form, setForm] = useState({ title: '', body: '', link: '' });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setItems(await api.get<Announcement[]>('/admin/announcements'));
      setError(null);
    } catch (err) {
      setError(errorText(err, 'Не удалось загрузить объявления.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const send = async (e: FormEvent) => {
    e.preventDefault();
    if (!form.title.trim()) {
      setError('Укажите заголовок объявления.');
      return;
    }
    setSending(true);
    setError(null);
    setNotice(null);
    try {
      const created = await api.post<Announcement>('/admin/announcements', {
        title: form.title.trim(),
        body: form.body,
        link: form.link.trim() || null,
      });
      setNotice(`Объявление отправлено ${created.delivered_to} пользователям.`);
      setForm({ title: '', body: '', link: '' });
      await load();
    } catch (err) {
      setError(errorText(err, 'Не удалось отправить объявление.'));
    } finally {
      setSending(false);
    }
  };

  const toggle = async (a: Announcement) => {
    try {
      await api.post<Announcement>(`/admin/announcements/${a.id}/active`, {
        is_blocked: !a.is_active,
      });
      await load();
    } catch (err) {
      setError(errorText(err, 'Не удалось изменить объявление.'));
    }
  };

  return (
    <div className="space-y-4">
      {error && <ErrorBox text={error} />}
      {notice && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300">
          {notice}
        </div>
      )}

      <form onSubmit={send} className="card space-y-3">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
          Новое объявление — уйдёт всем пользователям в уведомления
        </h2>
        <div>
          <label htmlFor="an-title" className="label">Заголовок</label>
          <input
            id="an-title"
            className="input"
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            maxLength={200}
            required
          />
        </div>
        <div>
          <label htmlFor="an-body" className="label">Текст</label>
          <textarea
            id="an-body"
            className="input min-h-[3rem]"
            value={form.body}
            onChange={(e) => setForm({ ...form, body: e.target.value })}
            maxLength={5000}
          />
        </div>
        <div>
          <label htmlFor="an-link" className="label">Ссылка внутри приложения (необязательно)</label>
          <input
            id="an-link"
            className="input"
            value={form.link}
            onChange={(e) => setForm({ ...form, link: e.target.value })}
            placeholder="/tests"
            maxLength={500}
          />
        </div>
        <button type="submit" className="btn-primary" disabled={sending}>
          {sending ? 'Отправка…' : 'Отправить объявление'}
        </button>
      </form>

      <div>
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
          История
        </h2>
        {loading ? (
          <p className="mt-2 text-slate-500">Загрузка…</p>
        ) : items.length === 0 ? (
          <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">Объявлений ещё не было.</p>
        ) : (
          <ul className="mt-2 space-y-2">
            {items.map((a) => (
              <li key={a.id} className="card">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-medium text-slate-900 dark:text-white">{a.title}</p>
                    {a.body && (
                      <p className="text-sm text-slate-600 dark:text-slate-300">{a.body}</p>
                    )}
                    <p className="mt-1 text-xs text-slate-400 dark:text-slate-500">
                      {a.created_at ? new Date(a.created_at).toLocaleString('ru-RU') : ''}
                      {a.link && ` · ${a.link}`}
                    </p>
                  </div>
                  <button
                    type="button"
                    className="btn-secondary shrink-0 !px-2 !py-1 text-xs"
                    onClick={() => void toggle(a)}
                  >
                    {a.is_active ? 'Отключить' : 'Включить'}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
