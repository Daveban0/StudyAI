import { FormEvent, useCallback, useEffect, useState } from 'react';
import { api, ApiError } from '../../api/client';

interface Goal {
  id: number;
  title: string;
  description: string | null;
  target_value: number;
  current_value: number;
  unit: string;
  deadline: string | null;
  status: 'active' | 'done' | 'cancelled';
  progress_percent: number;
  is_overdue: boolean;
}

const STATUS_LABELS: Record<string, string> = {
  active: 'В процессе',
  done: 'Выполнена',
  cancelled: 'Отменена',
};

/** Цели: создание, прогресс «+N», автозавершение, дедлайны. */
export default function GoalsPage() {
  const [goals, setGoals] = useState<Goal[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    title: '',
    description: '',
    target_value: '10',
    unit: 'заданий',
    deadline: '',
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setGoals(await api.get<Goal[]>('/goals'));
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось загрузить цели.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    if (saving) return;
    if (!form.title.trim()) {
      setError('Укажите название цели.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.post(
        '/goals',
        {
          title: form.title.trim(),
          description: form.description || null,
          target_value: Number(form.target_value) || 1,
          unit: form.unit || 'заданий',
          deadline: form.deadline || null,
        },
        {},
      );
      setForm({ title: '', description: '', target_value: '10', unit: 'заданий', deadline: '' });
      setShowForm(false);
      void load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось создать цель.');
    } finally {
      setSaving(false);
    }
  };

  const addProgress = async (goal: Goal, delta: number) => {
    try {
      await api.post(`/goals/${goal.id}/progress`, { delta }, {});
      void load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось обновить прогресс.');
    }
  };

  const setStatus = async (goal: Goal, status: string) => {
    try {
      await api.patch(`/goals/${goal.id}`, { status });
      void load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось изменить статус.');
    }
  };

  const remove = async (goal: Goal) => {
    if (!window.confirm(`Удалить цель «${goal.title}»?`)) return;
    try {
      await api.delete(`/goals/${goal.id}`, {});
      void load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось удалить цель.');
    }
  };

  const active = goals.filter((g) => g.status === 'active');
  const finished = goals.filter((g) => g.status !== 'active');

  const renderGoal = (goal: Goal) => (
    <li key={goal.id} className="card">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-slate-900 dark:text-white">
            {goal.title}
            {goal.is_overdue && (
              <span className="ml-2 rounded-full bg-red-100 px-2 py-0.5 text-xs text-red-700 dark:bg-red-950 dark:text-red-300">
                просрочена
              </span>
            )}
            {goal.status !== 'active' && (
              <span
                className={`ml-2 rounded-full px-2 py-0.5 text-xs ${
                  goal.status === 'done'
                    ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300'
                    : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
                }`}
              >
                {STATUS_LABELS[goal.status]}
              </span>
            )}
          </p>
          {goal.description && (
            <p className="mt-0.5 text-sm text-slate-500 dark:text-slate-400">
              {goal.description}
            </p>
          )}
          <div className="mt-2 flex items-center gap-2">
            <div
              role="progressbar"
              aria-valuenow={Math.round(goal.progress_percent)}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label={`Прогресс цели ${goal.title}`}
              className="h-2.5 flex-1 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800"
            >
              <div
                className={`h-full rounded-full transition-all ${
                  goal.status === 'done' ? 'bg-emerald-500' : 'bg-brand-500'
                }`}
                style={{ width: `${Math.min(goal.progress_percent, 100)}%` }}
              />
            </div>
            <span className="shrink-0 text-xs font-medium text-slate-600 dark:text-slate-400">
              {goal.current_value} / {goal.target_value} {goal.unit} (
              {Math.round(goal.progress_percent)}%)
            </span>
          </div>
          {goal.deadline && (
            <p className="mt-1 text-xs text-slate-400 dark:text-slate-500">
              Дедлайн: {new Date(goal.deadline).toLocaleDateString('ru-RU')}
            </p>
          )}
        </div>
        <div className="flex shrink-0 flex-col gap-1">
          {goal.status === 'active' && (
            <>
              <button
                type="button"
                className="btn-secondary !px-2 !py-1 text-xs"
                onClick={() => void addProgress(goal, 1)}
                aria-label={`Добавить прогресс: ${goal.title}`}
              >
                ＋1
              </button>
              <button
                type="button"
                className="btn-secondary !px-2 !py-1 text-xs"
                onClick={() => void setStatus(goal, 'done')}
              >
                ✓ Готово
              </button>
              <button
                type="button"
                className="btn-secondary !px-2 !py-1 text-xs"
                onClick={() => void setStatus(goal, 'cancelled')}
              >
                Отменить
              </button>
            </>
          )}
          <button
            type="button"
            className="btn-secondary !px-2 !py-1 text-xs"
            onClick={() => void remove(goal)}
            aria-label={`Удалить цель ${goal.title}`}
          >
            🗑
          </button>
        </div>
      </div>
    </li>
  );

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
          🎯 Мои цели
        </h1>
        <button
          type="button"
          className="btn-primary"
          onClick={() => {
            setShowForm((v) => !v);
            setError(null);
          }}
        >
          {showForm ? 'Закрыть' : '＋ Новая цель'}
        </button>
      </div>

      {error && (
        <div role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300">
          {error}
        </div>
      )}

      {showForm && (
        <form onSubmit={create} className="card mt-4 space-y-3">
          <div>
            <label htmlFor="g-title" className="label">Название</label>
            <input
              id="g-title"
              className="input"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="Например: Пройти 30 тестов за месяц"
              maxLength={200}
              required
            />
          </div>
          <div>
            <label htmlFor="g-desc" className="label">Описание</label>
            <textarea
              id="g-desc"
              className="input min-h-[3rem]"
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              maxLength={2000}
            />
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label htmlFor="g-target" className="label">Цель (число)</label>
              <input
                id="g-target"
                type="number"
                min={1}
                step="any"
                className="input"
                value={form.target_value}
                onChange={(e) => setForm({ ...form, target_value: e.target.value })}
                required
              />
            </div>
            <div>
              <label htmlFor="g-unit" className="label">Единица</label>
              <input
                id="g-unit"
                className="input"
                value={form.unit}
                onChange={(e) => setForm({ ...form, unit: e.target.value })}
                maxLength={32}
              />
            </div>
            <div>
              <label htmlFor="g-deadline" className="label">Дедлайн</label>
              <input
                id="g-deadline"
                type="date"
                className="input"
                value={form.deadline}
                onChange={(e) => setForm({ ...form, deadline: e.target.value })}
              />
            </div>
          </div>
          <button type="submit" className="btn-primary" disabled={saving}>
            {saving ? 'Сохранение…' : 'Создать цель'}
          </button>
        </form>
      )}

      {loading ? (
        <p className="mt-8 text-center text-slate-500 dark:text-slate-400">Загрузка…</p>
      ) : goals.length === 0 ? (
        <div className="mt-12 text-center">
          <div className="text-4xl" aria-hidden="true">🏆</div>
          <p className="mt-2 font-medium text-slate-900 dark:text-white">
            Целей пока нет
          </p>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Поставьте первую цель — и отслеживайте прогресс.
          </p>
        </div>
      ) : (
        <>
          {active.length > 0 && (
            <section className="mt-6" aria-labelledby="active-goals">
              <h2 id="active-goals" className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Активные
              </h2>
              <ul className="mt-2 space-y-3">{active.map(renderGoal)}</ul>
            </section>
          )}
          {finished.length > 0 && (
            <section className="mt-8" aria-labelledby="done-goals">
              <h2 id="done-goals" className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Завершённые
              </h2>
              <ul className="mt-2 space-y-3 opacity-90">{finished.map(renderGoal)}</ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}
