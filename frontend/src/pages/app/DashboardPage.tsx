import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, ApiError } from '../../api/client';

interface Summary {
  streak_days: number;
  total_ai_requests: number;
  total_tests: number;
  avg_test_percent: number;
  total_study_minutes: number;
}

interface ScheduleItem {
  id: number;
  title: string;
  kind: string;
  start_at: string;
  status: string;
}

interface Goal {
  id: number;
  title: string;
  progress_percent: number;
  unit: string;
}

interface AttemptItem {
  id: number;
  score: number;
  total: number;
  created_at: string;
}

function formatMinutes(min: number): string {
  if (min < 60) return `${min} мин`;
  const h = Math.floor(min / 60);
  const m = min % 60;
  return m ? `${h} ч ${m} мин` : `${h} ч`;
}

/** Главная: ключевые цифры, ближайшие события, цели, свежие результаты. */
export default function DashboardPage() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [events, setEvents] = useState<ScheduleItem[]>([]);
  const [goals, setGoals] = useState<Goal[]>([]);
  const [recent, setRecent] = useState<AttemptItem[]>([]);
  const [studyToday, setStudyToday] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const [s, ev, gl, st] = await Promise.all([
          api.get<Summary>('/stats/summary').catch(() => null),
          api
            .get<ScheduleItem[]>(
              `/schedule?start=${new Date().toISOString()}`,
            )
            .catch(() => [] as ScheduleItem[]),
          api.get<Goal[]>('/goals?status=active').catch(() => [] as Goal[]),
          api.get<{ seconds: number }>('/study-sessions/today').catch(() => ({
            seconds: 0,
          })),
        ]);
        if (!alive) return;
        setSummary(s);
        setEvents(ev.slice(0, 3));
        setGoals(gl.slice(0, 3));
        setStudyToday(st.seconds);
        // Свежие результаты тестов — по первому тесту из списка
        const quizzes = await api
          .get<{ id: number }[]>('/quizzes')
          .catch(() => [] as { id: number }[]);
        if (quizzes.length > 0) {
          const attempts = await api
            .get<AttemptItem[]>(`/quizzes/${quizzes[0].id}/attempts`)
            .catch(() => [] as AttemptItem[]);
          if (alive) setRecent(attempts.slice(0, 3));
        }
      } catch (err) {
        if (alive) {
          setError(
            err instanceof ApiError ? err.message : 'Не удалось загрузить данные.',
          );
        }
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  const hour = new Date().getHours();
  const greeting =
    hour < 5
      ? 'Доброй ночи'
      : hour < 12
        ? 'Доброе утро'
        : hour < 18
          ? 'Добрый день'
          : 'Добрый вечер';

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
        {greeting}! 👋
      </h1>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
        Вот что происходит в твоём обучении.
      </p>

      {error && (
        <div role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300">
          {error}
        </div>
      )}

      {/* Ключевые цифры */}
      <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="card text-center">
          <p className="text-3xl font-bold text-amber-600 dark:text-amber-400">
            🔥 {summary?.streak_days ?? '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            дней подряд
          </p>
        </div>
        <div className="card text-center">
          <p className="text-3xl font-bold text-brand-600 dark:text-brand-400">
            {studyToday !== null ? formatMinutes(Math.floor(studyToday / 60)) : '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            сегодня за учёбой
          </p>
        </div>
        <div className="card text-center">
          <p className="text-3xl font-bold text-sky-600 dark:text-sky-400">
            {summary ? `${summary.total_tests}` : '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            тестов пройдено
          </p>
        </div>
        <div className="card text-center">
          <p className="text-3xl font-bold text-emerald-600 dark:text-emerald-400">
            {summary && summary.total_tests > 0
              ? `${summary.avg_test_percent}%`
              : '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            средний результат
          </p>
        </div>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        {/* Ближайшие события */}
        <section aria-labelledby="dash-events" className="card">
          <div className="flex items-center justify-between">
            <h2 id="dash-events" className="font-semibold text-slate-900 dark:text-white">
              📅 Ближайшее
            </h2>
            <Link
              to="/app/schedule"
              className="text-sm text-brand-600 hover:underline dark:text-brand-400"
            >
              Расписание →
            </Link>
          </div>
          {events.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
              Событий нет.{' '}
              <Link to="/app/schedule" className="text-brand-600 hover:underline">
                Добавить
              </Link>
            </p>
          ) : (
            <ul className="mt-3 space-y-2">
              {events.map((e) => (
                <li key={e.id} className="flex items-center justify-between gap-2 text-sm">
                  <span className="truncate text-slate-700 dark:text-slate-300">
                    {e.title}
                  </span>
                  <span className="shrink-0 text-xs text-slate-500 dark:text-slate-400">
                    {new Date(e.start_at).toLocaleString('ru-RU', {
                      day: '2-digit',
                      month: 'short',
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Цели */}
        <section aria-labelledby="dash-goals" className="card">
          <div className="flex items-center justify-between">
            <h2 id="dash-goals" className="font-semibold text-slate-900 dark:text-white">
              🎯 Цели
            </h2>
            <Link
              to="/app/goals"
              className="text-sm text-brand-600 hover:underline dark:text-brand-400"
            >
              Все цели →
            </Link>
          </div>
          {goals.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
              Активных целей нет.{' '}
              <Link to="/app/goals" className="text-brand-600 hover:underline">
                Поставить цель
              </Link>
            </p>
          ) : (
            <ul className="mt-3 space-y-3">
              {goals.map((g) => (
                <li key={g.id}>
                  <div className="flex items-center justify-between text-sm">
                    <span className="truncate text-slate-700 dark:text-slate-300">
                      {g.title}
                    </span>
                    <span className="shrink-0 text-xs text-slate-500 dark:text-slate-400">
                      {Math.round(g.progress_percent)}%
                    </span>
                  </div>
                  <div
                    role="progressbar"
                    aria-valuenow={Math.round(g.progress_percent)}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-label={`Прогресс: ${g.title}`}
                    className="mt-1 h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800"
                  >
                    <div
                      className="h-full rounded-full bg-brand-500 transition-all"
                      style={{ width: `${Math.min(g.progress_percent, 100)}%` }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Быстрые действия */}
        <section aria-labelledby="dash-actions" className="card">
          <h2 id="dash-actions" className="font-semibold text-slate-900 dark:text-white">
            ⚡ Быстрые действия
          </h2>
          <div className="mt-3 grid grid-cols-2 gap-2">
            <Link to="/app/tutor" className="btn-secondary justify-center">
              🤖 Спросить ИИ
            </Link>
            <Link to="/app/solve" className="btn-secondary justify-center">
              📸 Решить по фото
            </Link>
            <Link to="/app/tests" className="btn-secondary justify-center">
              🧪 Пройти тест
            </Link>
            <Link to="/app/notes" className="btn-secondary justify-center">
              📝 Конспекты
            </Link>
          </div>
        </section>

        {/* Свежие результаты */}
        <section aria-labelledby="dash-recent" className="card">
          <h2 id="dash-recent" className="font-semibold text-slate-900 dark:text-white">
            📊 Свежие результаты
          </h2>
          {recent.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
              Тестов пока нет.{' '}
              <Link to="/app/tests" className="text-brand-600 hover:underline">
                Создать тест
              </Link>
            </p>
          ) : (
            <ul className="mt-3 space-y-2 text-sm">
              {recent.map((a) => (
                <li key={a.id} className="flex items-center justify-between">
                  <span className="text-slate-600 dark:text-slate-400">
                    {new Date(a.created_at).toLocaleString('ru-RU', {
                      day: '2-digit',
                      month: 'short',
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </span>
                  <span className="font-medium text-slate-900 dark:text-white">
                    {a.score}/{a.total}{' '}
                    <span
                      className={
                        a.score / Math.max(a.total, 1) >= 0.7
                          ? 'text-emerald-600 dark:text-emerald-400'
                          : 'text-amber-600 dark:text-amber-400'
                      }
                    >
                      ({Math.round((a.score / Math.max(a.total, 1)) * 100)}%)
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
