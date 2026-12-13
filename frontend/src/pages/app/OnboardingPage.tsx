import { FormEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, ApiError } from '../../api/client';
import { useAuthStore } from '../../store/authStore';
import {
  EDUCATION_LEVELS,
  EXPLANATION_FORMATS,
  SUBJECTS,
  detectTimezone,
} from '../../utils/subjects';

interface ProfileResponse {
  id: number;
  is_onboarded: boolean;
  name: string;
}

/**
 * Онбординг при первом входе: профиль, класс, предметы, цели,
 * формат объяснений и часовой пояс (автоопределение из браузера).
 */
export default function OnboardingPage() {
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);

  const [name, setName] = useState(user?.name ?? '');
  const [grade, setGrade] = useState('');
  const [educationLevel, setEducationLevel] = useState('старшая школа');
  const [subjects, setSubjects] = useState<string[]>([]);
  const [goals, setGoals] = useState('');
  const [format, setFormat] = useState('подробно с примерами');
  const [timezone, setTimezone] = useState(detectTimezone);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const toggleSubject = (s: string) =>
    setSubjects((prev) =>
      prev.includes(s) ? prev.filter((x) => x !== s) : [...prev, s],
    );

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!name.trim()) {
      setError('Укажите имя или псевдоним.');
      return;
    }
    if (!timezone.trim()) {
      setError('Укажите часовой пояс.');
      return;
    }

    setSaving(true);
    try {
      const profile = await api.post<ProfileResponse>('/users/me/onboarding', {
        name: name.trim(),
        grade: grade.trim() || null,
        education_level: educationLevel,
        subjects,
        study_goals: goals.trim() || null,
        explanation_format: format,
        timezone: timezone.trim(),
      });
      if (user) {
        setUser({ ...user, is_onboarded: profile.is_onboarded, name: profile.name });
      }
      navigate('/app', { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        // Сессия потеряна (браузер не сохранил cookie/токен) — на форму входа,
        // но профиль не теряем: значения формы остаются у пользователя в полях.
        navigate('/login', { replace: true });
        return;
      }
      setError(
        err instanceof ApiError
          ? err.message
          : 'Не удалось сохранить профиль. Попробуйте позже.',
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-10 dark:bg-slate-950">
      <div className="mx-auto max-w-2xl">
        <div className="mb-6 text-center">
          <span className="text-4xl" aria-hidden="true">
            🎓
          </span>
          <h1 className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">
            Добро пожаловать в Study AI!
          </h1>
          <p className="mt-1 text-slate-600 dark:text-slate-400">
            Заполните профиль — ИИ будет объяснять с учётом вашего уровня и
            предметов. Все функции бесплатны.
          </p>
        </div>

        <form onSubmit={onSubmit} className="card space-y-5">
          {error && (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
            >
              {error}
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="ob-name" className="label">
                Имя или псевдоним *
              </label>
              <input
                id="ob-name"
                className="input"
                required
                maxLength={50}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="ob-grade" className="label">
                Класс или курс
              </label>
              <input
                id="ob-grade"
                className="input"
                placeholder="например, 9 класс"
                maxLength={32}
                value={grade}
                onChange={(e) => setGrade(e.target.value)}
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="ob-level" className="label">
                Уровень образования
              </label>
              <select
                id="ob-level"
                className="input"
                value={educationLevel}
                onChange={(e) => setEducationLevel(e.target.value)}
              >
                {EDUCATION_LEVELS.map((l) => (
                  <option key={l} value={l}>
                    {l}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="ob-tz" className="label">
                Часовой пояс
              </label>
              <input
                id="ob-tz"
                className="input"
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
                required
              />
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                Определён автоматически — можно изменить.
              </p>
            </div>
          </div>

          <fieldset>
            <legend className="label">Основные предметы</legend>
            <div className="flex flex-wrap gap-2">
              {SUBJECTS.map((s) => {
                const active = subjects.includes(s);
                return (
                  <button
                    key={s}
                    type="button"
                    onClick={() => toggleSubject(s)}
                    aria-pressed={active}
                    className={`rounded-full border px-3 py-1.5 text-sm capitalize ${
                      active
                        ? 'border-brand-600 bg-brand-600 text-white'
                        : 'border-slate-300 bg-white text-slate-600 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300'
                    }`}
                  >
                    {s}
                  </button>
                );
              })}
            </div>
          </fieldset>

          <div>
            <label htmlFor="ob-goals" className="label">
              Учебные цели
            </label>
            <textarea
              id="ob-goals"
              className="input min-h-[80px]"
              placeholder="например: разобрать алгебру и поступить на программирование"
              maxLength={2000}
              value={goals}
              onChange={(e) => setGoals(e.target.value)}
            />
          </div>

          <div>
            <label htmlFor="ob-format" className="label">
              Предпочтительный формат объяснений
            </label>
            <select
              id="ob-format"
              className="input"
              value={format}
              onChange={(e) => setFormat(e.target.value)}
            >
              {EXPLANATION_FORMATS.map((f) => (
                <option key={f} value={f}>
                  {f}
                </option>
              ))}
            </select>
          </div>

          <button type="submit" className="btn-primary w-full" disabled={saving}>
            {saving ? 'Сохраняем…' : 'Начать учиться'}
          </button>
        </form>
      </div>
    </div>
  );
}
