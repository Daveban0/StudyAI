import { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api, ApiError } from '../../api/client';

interface ActivityPoint {
  date: string;
  ai_requests: number;
  tests_passed: number;
  study_minutes: number;
  notes_created: number;
  tasks_solved: number;
}

interface SubjectBreakdown {
  subject: string;
  count: number;
}

interface PeriodDelta {
  metric: string;
  current: number;
  previous: number;
  percent_change: number | null;
}

interface Summary {
  streak_days: number;
  total_ai_requests: number;
  total_tests: number;
  avg_test_percent: number;
  total_study_minutes: number;
  total_notes: number;
  total_chat_messages: number;
  total_tasks_solved: number;
  activity: ActivityPoint[];
  subjects: SubjectBreakdown[];
  comparison: PeriodDelta[];
}

const METRIC_LABELS: Record<string, string> = {
  ai_requests: 'Запросы к ИИ',
  tests_passed: 'Тесты',
  study_minutes: 'Минуты обучения',
};

const PIE_COLORS = [
  '#0ea5e9', '#8b5cf6', '#10b981', '#f59e0b',
  '#ef4444', '#6366f1', '#14b8a6', '#f97316',
];

function formatMinutes(min: number): string {
  if (min < 60) return `${min} мин`;
  const h = Math.floor(min / 60);
  return `${h} ч ${min % 60} мин`;
}

/** Статистика: сводка, график за 14 дней, предметы, сравнение периодов. */
export default function StatsPage() {
  const [data, setData] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      try {
        setData(await api.get<Summary>('/stats/summary?days=14'));
      } catch (err) {
        setError(
          err instanceof ApiError ? err.message : 'Не удалось загрузить статистику.',
        );
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  if (loading) {
    return (
      <p className="py-16 text-center text-slate-500 dark:text-slate-400">
        Загрузка…
      </p>
    );
  }

  if (error || !data) {
    return (
      <div role="alert" className="mx-auto mt-8 max-w-lg rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300">
        {error ?? 'Нет данных.'}
      </div>
    );
  }

  const chartData = data.activity.map((p) => ({
    ...p,
    day: new Date(p.date).toLocaleDateString('ru-RU', {
      day: '2-digit',
      month: '2-digit',
    }),
  }));

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
        📊 Статистика
      </h1>

      {/* Сводные карточки */}
      <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="card text-center">
          <p className="text-3xl font-bold text-amber-600 dark:text-amber-400">
            🔥 {data.streak_days}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">дней подряд</p>
        </div>
        <div className="card text-center">
          <p className="text-3xl font-bold text-brand-600 dark:text-brand-400">
            {data.total_ai_requests}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            запросов к ИИ
          </p>
        </div>
        <div className="card text-center">
          <p className="text-3xl font-bold text-sky-600 dark:text-sky-400">
            {data.total_tests}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            тестов · средний {data.avg_test_percent}%
          </p>
        </div>
        <div className="card text-center">
          <p className="text-3xl font-bold text-emerald-600 dark:text-emerald-400">
            {formatMinutes(data.total_study_minutes)}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            всего за учёбой
          </p>
        </div>
      </div>

      {/* График активности */}
      <section className="card mt-6" aria-labelledby="activity-title">
        <h2 id="activity-title" className="font-semibold text-slate-900 dark:text-white">
          Активность за 14 дней
        </h2>
        <div className="mt-4 h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" className="opacity-40" />
              <XAxis dataKey="day" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
              <Tooltip
                formatter={(value, name) => [
                  value,
                  String(name) === 'tests_passed'
                    ? 'Тесты'
                    : String(name) === 'study_minutes'
                      ? 'Минуты'
                      : 'Запросы ИИ',
                ]}
              />
              <Bar dataKey="ai_requests" fill="#0ea5e9" name="ai_requests" stackId="a" />
              <Bar dataKey="tests_passed" fill="#8b5cf6" name="tests_passed" stackId="a" />
              <Bar dataKey="study_minutes" fill="#10b981" name="study_minutes" stackId="a" />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <p className="mt-2 flex flex-wrap gap-4 text-xs text-slate-500 dark:text-slate-400">
          <span className="flex items-center gap-1">
            <span className="inline-block h-2 w-2 rounded-sm bg-[#0ea5e9]" /> Запросы ИИ
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2 w-2 rounded-sm bg-[#8b5cf6]" /> Тесты
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2 w-2 rounded-sm bg-[#10b981]" /> Минуты
          </span>
        </p>
      </section>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        {/* Предметы */}
        <section className="card" aria-labelledby="subjects-title">
          <h2 id="subjects-title" className="font-semibold text-slate-900 dark:text-white">
            По предметам
          </h2>
          {data.subjects.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
              Пока нет данных — пройдите тест или создайте конспект с предметом.
            </p>
          ) : (
            <div className="mt-4 flex items-center gap-4">
              <div className="h-44 w-44">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={data.subjects}
                      dataKey="count"
                      nameKey="subject"
                      innerRadius={40}
                      outerRadius={70}
                      paddingAngle={2}
                    >
                      {data.subjects.map((_, i) => (
                        <Cell
                          key={i}
                          fill={PIE_COLORS[i % PIE_COLORS.length]}
                        />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <ul className="flex-1 space-y-1 text-sm">
                {data.subjects.map((s, i) => (
                  <li key={s.subject} className="flex items-center gap-2">
                    <span
                      aria-hidden="true"
                      className="inline-block h-2.5 w-2.5 rounded-sm"
                      style={{
                        backgroundColor: PIE_COLORS[i % PIE_COLORS.length],
                      }}
                    />
                    <span className="capitalize text-slate-700 dark:text-slate-300">
                      {s.subject}
                    </span>
                    <span className="ml-auto text-slate-500 dark:text-slate-400">
                      {s.count}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>

        {/* Сравнение периодов */}
        <section className="card" aria-labelledby="compare-title">
          <h2 id="compare-title" className="font-semibold text-slate-900 dark:text-white">
            7 дней против предыдущих 7
          </h2>
          <ul className="mt-3 space-y-3">
            {data.comparison.map((c) => (
              <li key={c.metric} className="flex items-center justify-between gap-2">
                <span className="text-sm text-slate-700 dark:text-slate-300">
                  {METRIC_LABELS[c.metric] ?? c.metric}
                </span>
                <span className="text-sm">
                  <span className="text-slate-500 dark:text-slate-400">
                    {c.previous} →{' '}
                  </span>
                  <span className="font-medium text-slate-900 dark:text-white">
                    {c.current}
                  </span>
                  {c.percent_change !== null && (
                    <span
                      className={`ml-2 font-semibold ${
                        c.percent_change >= 0
                          ? 'text-emerald-600 dark:text-emerald-400'
                          : 'text-red-600 dark:text-red-400'
                      }`}
                    >
                      {c.percent_change >= 0 ? '▲' : '▼'}{' '}
                      {Math.abs(c.percent_change)}%
                    </span>
                  )}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-4 text-xs text-slate-500 dark:text-slate-400">
            Всего: конспектов {data.total_notes} · сообщений ИИ{' '}
            {data.total_chat_messages} · решено заданий {data.total_tasks_solved}
          </p>
        </section>
      </div>
    </div>
  );
}
