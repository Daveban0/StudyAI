import { FormEvent, useCallback, useEffect, useState } from 'react';
import { api, ApiError } from '../../api/client';
import { SUBJECTS } from '../../utils/subjects';

interface Reminder {
  id: number;
  schedule_id: number | null;
  remind_at: string;
  message: string;
  is_sent: boolean;
}

interface ScheduleItem {
  id: number;
  title: string;
  kind: string;
  subject: string | null;
  start_at: string;
  end_at: string | null;
  notes: string | null;
  is_completed: boolean;
  status: 'planned' | 'done' | 'missed';
  reminders: Reminder[];
}

const KIND_LABELS: Record<string, string> = {
  lesson: 'Урок',
  task: 'Задача',
  deadline: 'Дедлайн',
  other: 'Другое',
};

const KIND_ICONS: Record<string, string> = {
  lesson: '📚',
  task: '✅',
  deadline: '⏰',
  other: '📌',
};

const STATUS_LABELS: Record<string, string> = {
  planned: 'Запланировано',
  done: 'Выполнено',
  missed: 'Пропущено',
};

function toLocalInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString('ru-RU', {
    weekday: 'short',
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
}

interface FormState {
  title: string;
  kind: string;
  subject: string;
  start_at: string;
  end_at: string;
  notes: string;
  reminder_at: string;
  reminder_message: string;
}

const EMPTY_FORM: FormState = {
  title: '',
  kind: 'task',
  subject: '',
  start_at: toLocalInput(new Date(Date.now() + 3600_000)),
  end_at: '',
  notes: '',
  reminder_at: '',
  reminder_message: '',
};

/** Расписание: события, напоминания, статусы planned/done/missed. */
export default function SchedulePage() {
  const [items, setItems] = useState<ScheduleItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState<FormState | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get<ScheduleItem[]>('/schedule');
      setItems(data);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось загрузить расписание.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!form || saving) return;
    if (!form.title.trim()) {
      setError('Укажите название события.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.post(
        '/schedule',
        {
          title: form.title.trim(),
          kind: form.kind,
          subject: form.subject || null,
          start_at: new Date(form.start_at).toISOString(),
          end_at: form.end_at ? new Date(form.end_at).toISOString() : null,
          notes: form.notes || null,
          reminder_at: form.reminder_at
            ? new Date(form.reminder_at).toISOString()
            : null,
          reminder_message: form.reminder_message || null,
        },
        {},
      );
      setForm(null);
      void load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось сохранить событие.');
    } finally {
      setSaving(false);
    }
  };

  const toggleDone = async (item: ScheduleItem) => {
    try {
      await api.patch(`/schedule/${item.id}/status`, {
        is_completed: !item.is_completed,
      });
      void load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось обновить статус.');
    }
  };

  const remove = async (item: ScheduleItem) => {
    if (!window.confirm(`Удалить событие «${item.title}»?`)) return;
    try {
      await api.delete(`/schedule/${item.id}`, {});
      void load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось удалить событие.');
    }
  };

  const removeReminder = async (r: Reminder) => {
    try {
      await api.delete(`/schedule/reminders/${r.id}`, {});
      void load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось удалить напоминание.');
    }
  };

  const upcoming = items.filter((i) => i.status === 'planned');
  const past = items.filter((i) => i.status !== 'planned');

  const renderItem = (item: ScheduleItem) => (
    <li key={item.id} className="card">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold text-slate-900 dark:text-white">
            <span aria-hidden="true">{KIND_ICONS[item.kind] ?? '📌'} </span>
            {item.title}
            {item.subject && (
              <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-normal capitalize text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                {item.subject}
              </span>
            )}
          </p>
          <p className="mt-0.5 text-sm text-slate-500 dark:text-slate-400">
            {formatDate(item.start_at)}
            {item.end_at && ` — ${formatDate(item.end_at)}`}
            {' · '}
            {KIND_LABELS[item.kind] ?? item.kind}
          </p>
          {item.notes && (
            <p className="mt-1 whitespace-pre-wrap text-sm text-slate-600 dark:text-slate-400">
              {item.notes}
            </p>
          )}
          {item.reminders.length > 0 && (
            <ul className="mt-2 space-y-1">
              {item.reminders.map((r) => (
                <li key={r.id} className="flex items-center gap-2 text-xs text-amber-700 dark:text-amber-400">
                  <span aria-hidden="true">⏰</span>
                  {formatDate(r.remind_at)} — {r.message}
                  {r.is_sent && <span className="text-slate-400">(отправлено)</span>}
                  <button
                    type="button"
                    className="text-slate-400 hover:text-red-600"
                    onClick={() => void removeReminder(r)}
                    aria-label="Удалить напоминание"
                  >
                    ✕
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="flex shrink-0 flex-col items-end gap-2">
          <span
            className={`rounded-full px-2 py-0.5 text-xs font-medium ${
              item.status === 'done'
                ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300'
                : item.status === 'missed'
                  ? 'bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300'
                  : 'bg-sky-100 text-sky-700 dark:bg-sky-950 dark:text-sky-300'
            }`}
          >
            {STATUS_LABELS[item.status]}
          </span>
          <div className="flex gap-1">
            <button
              type="button"
              className="btn-secondary !px-2 !py-1 text-xs"
              onClick={() => void toggleDone(item)}
            >
              {item.is_completed ? '↩ Вернуть' : '✓ Выполнено'}
            </button>
            <button
              type="button"
              className="btn-secondary !px-2 !py-1 text-xs"
              onClick={() => void remove(item)}
              aria-label={`Удалить ${item.title}`}
            >
              🗑
            </button>
          </div>
        </div>
      </div>
    </li>
  );

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
          📅 Расписание
        </h1>
        <button
          type="button"
          className="btn-primary"
          onClick={() => {
            setForm({ ...EMPTY_FORM });
            setError(null);
          }}
        >
          ＋ Событие
        </button>
      </div>

      {error && (
        <div role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300">
          {error}
        </div>
      )}

      {/* Форма события */}
      {form && (
        <form onSubmit={save} className="card mt-4 space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label htmlFor="s-title" className="label">Название</label>
              <input
                id="s-title"
                className="input"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                placeholder="Например: Контрольная по физике"
                maxLength={200}
                required
              />
            </div>
            <div>
              <label htmlFor="s-kind" className="label">Тип</label>
              <select
                id="s-kind"
                className="input"
                value={form.kind}
                onChange={(e) => setForm({ ...form, kind: e.target.value })}
              >
                <option value="lesson">Урок</option>
                <option value="task">Задача</option>
                <option value="deadline">Дедлайн</option>
                <option value="other">Другое</option>
              </select>
            </div>
            <div>
              <label htmlFor="s-subject" className="label">Предмет</label>
              <select
                id="s-subject"
                className="input capitalize"
                value={form.subject}
                onChange={(e) => setForm({ ...form, subject: e.target.value })}
              >
                <option value="">—</option>
                {SUBJECTS.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="s-start" className="label">Начало</label>
              <input
                id="s-start"
                type="datetime-local"
                className="input"
                value={form.start_at}
                onChange={(e) => setForm({ ...form, start_at: e.target.value })}
                required
              />
            </div>
            <div>
              <label htmlFor="s-end" className="label">Окончание</label>
              <input
                id="s-end"
                type="datetime-local"
                className="input"
                value={form.end_at}
                onChange={(e) => setForm({ ...form, end_at: e.target.value })}
              />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="s-notes" className="label">Заметки</label>
              <textarea
                id="s-notes"
                className="input min-h-[4rem]"
                value={form.notes}
                onChange={(e) => setForm({ ...form, notes: e.target.value })}
                maxLength={5000}
              />
            </div>
            <div>
              <label htmlFor="s-rem-at" className="label">Напоминание (время)</label>
              <input
                id="s-rem-at"
                type="datetime-local"
                className="input"
                value={form.reminder_at}
                onChange={(e) => setForm({ ...form, reminder_at: e.target.value })}
              />
            </div>
            <div>
              <label htmlFor="s-rem-msg" className="label">Текст напоминания</label>
              <input
                id="s-rem-msg"
                className="input"
                value={form.reminder_message}
                onChange={(e) =>
                  setForm({ ...form, reminder_message: e.target.value })
                }
                placeholder="Подготовь конспект!"
                maxLength={500}
              />
            </div>
          </div>
          <div className="flex gap-2">
            <button type="submit" className="btn-primary" disabled={saving}>
              {saving ? 'Сохранение…' : 'Сохранить'}
            </button>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setForm(null)}
            >
              Отмена
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <p className="mt-8 text-center text-slate-500 dark:text-slate-400">Загрузка…</p>
      ) : items.length === 0 ? (
        <div className="mt-12 text-center">
          <div className="text-4xl" aria-hidden="true">🗓</div>
          <p className="mt-2 font-medium text-slate-900 dark:text-white">
            В расписании пока пусто
          </p>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Добавьте уроки, задачи и дедлайны — с напоминаниями.
          </p>
        </div>
      ) : (
        <>
          {upcoming.length > 0 && (
            <section className="mt-6" aria-labelledby="upcoming">
              <h2 id="upcoming" className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Ближайшие события
              </h2>
              <ul className="mt-2 space-y-3">{upcoming.map(renderItem)}</ul>
            </section>
          )}
          {past.length > 0 && (
            <section className="mt-8" aria-labelledby="past">
              <h2 id="past" className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Прошедшие
              </h2>
              <ul className="mt-2 space-y-3 opacity-90">{past.map(renderItem)}</ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}
