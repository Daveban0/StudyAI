import { FormEvent, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, ApiError } from '../../api/client';
import SubjectsEditor from '../../components/SubjectsEditor';
import { useAuthStore } from '../../store/authStore';
import {
  EDUCATION_LEVELS,
  EXPLANATION_FORMATS,
  detectTimezone,
} from '../../utils/subjects';

interface Profile {
  id: number;
  email: string;
  name: string;
  role: string;
  is_onboarded: boolean;
  timezone: string;
  grade: string | null;
  education_level: string | null;
  study_goals: string | null;
  explanation_format: string | null;
  theme: string;
  notify_browser: boolean;
  notify_email: boolean;
  subjects: string[];
}

/** Настройки и профиль: данные, предметы, смена пароля, удаление аккаунта. */
export default function SettingsPage() {
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);

  const [profile, setProfile] = useState<Profile | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Форма профиля
  const [name, setName] = useState('');
  const [grade, setGrade] = useState('');
  const [level, setLevel] = useState('старшая школа');
  const [goals, setGoals] = useState('');
  const [format, setFormat] = useState('подробно с примерами');
  const [timezone, setTimezone] = useState('Europe/Moscow');
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileMessage, setProfileMessage] = useState<string | null>(null);
  const [profileError, setProfileError] = useState<string | null>(null);

  // Смена пароля
  const [curPwd, setCurPwd] = useState('');
  const [newPwd, setNewPwd] = useState('');
  const [pwdMessage, setPwdMessage] = useState<string | null>(null);
  const [pwdError, setPwdError] = useState<string | null>(null);
  const [pwdSaving, setPwdSaving] = useState(false);

  // Удаление аккаунта
  const [delPwd, setDelPwd] = useState('');
  const [delConfirm, setDelConfirm] = useState(false);
  const [delError, setDelError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const p = await api.get<Profile>('/users/me/profile');
        if (cancelled) return;
        setProfile(p);
        setName(p.name);
        setGrade(p.grade ?? '');
        setLevel(p.education_level ?? 'старшая школа');
        setGoals(p.study_goals ?? '');
        setFormat(p.explanation_format ?? 'подробно с примерами');
        setTimezone(p.timezone);
      } catch (err) {
        if (!cancelled) {
          setLoadError(
            err instanceof ApiError ? err.message : 'Не удалось загрузить профиль.',
          );
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const saveProfile = async (e: FormEvent) => {
    e.preventDefault();
    setProfileMessage(null);
    setProfileError(null);
    if (!name.trim()) {
      setProfileError('Имя не может быть пустым.');
      return;
    }
    setSavingProfile(true);
    try {
      const p = await api.patch<Profile>('/users/me/profile', {
        name: name.trim(),
        grade: grade.trim() || null,
        education_level: level,
        study_goals: goals.trim() || null,
        explanation_format: format,
        timezone: timezone.trim() || detectTimezone(),
      });
      setProfile(p);
      if (user) setUser({ ...user, name: p.name });
      setProfileMessage('Профиль сохранён ✓');
    } catch (err) {
      setProfileError(
        err instanceof ApiError ? err.message : 'Не удалось сохранить профиль.',
      );
    } finally {
      setSavingProfile(false);
    }
  };

  const changePassword = async (e: FormEvent) => {
    e.preventDefault();
    setPwdMessage(null);
    setPwdError(null);
    setPwdSaving(true);
    try {
      await api.post('/auth/password', {
        current_password: curPwd,
        new_password: newPwd,
      });
      setPwdMessage('Пароль изменён. Прежние сессии отозваны ✓');
      setCurPwd('');
      setNewPwd('');
    } catch (err) {
      setPwdError(
        err instanceof ApiError ? err.message : 'Не удалось изменить пароль.',
      );
    } finally {
      setPwdSaving(false);
    }
  };

  const deleteAccount = async (e: FormEvent) => {
    e.preventDefault();
    setDelError(null);
    if (!delConfirm) {
      setDelError('Подтвердите, что понимаете необратимость удаления.');
      return;
    }
    setDeleting(true);
    try {
      await api.delete('/users/me', { body: { password: delPwd } });
      setUser(null);
      navigate('/', { replace: true, state: { flash: 'Аккаунт удалён.' } });
    } catch (err) {
      setDelError(
        err instanceof ApiError ? err.message : 'Не удалось удалить аккаунт.',
      );
    } finally {
      setDeleting(false);
    }
  };

  if (loadError) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
        <div role="alert" className="card border-red-200 text-red-700 dark:border-red-900 dark:text-red-300">
          {loadError}
        </div>
      </div>
    );
  }

  if (!profile) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
        <div className="card animate-pulse space-y-3" aria-busy="true" aria-label="Загрузка">
          <div className="h-6 w-1/3 rounded bg-slate-200 dark:bg-slate-800" />
          <div className="h-4 w-2/3 rounded bg-slate-200 dark:bg-slate-800" />
          <div className="h-4 w-1/2 rounded bg-slate-200 dark:bg-slate-800" />
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
      <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
        Настройки и профиль
      </h1>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
        {profile.email} · {profile.role === 'admin' ? 'администратор' : 'ученик'}
      </p>

      {/* Профиль */}
      <section className="card mt-6" aria-labelledby="s-profile">
        <h2 id="s-profile" className="text-lg font-semibold text-slate-900 dark:text-white">
          Профиль
        </h2>
        {profileMessage && (
          <p className="mt-2 text-sm text-emerald-600 dark:text-emerald-400" role="status">
            {profileMessage}
          </p>
        )}
        {profileError && (
          <p className="mt-2 text-sm text-red-600 dark:text-red-400" role="alert">
            {profileError}
          </p>
        )}
        <form onSubmit={saveProfile} className="mt-4 space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="s-name" className="label">Имя</label>
              <input id="s-name" className="input" maxLength={50} value={name}
                onChange={(e) => setName(e.target.value)} required />
            </div>
            <div>
              <label htmlFor="s-grade" className="label">Класс или курс</label>
              <input id="s-grade" className="input" maxLength={32} value={grade}
                onChange={(e) => setGrade(e.target.value)} placeholder="9 класс" />
            </div>
            <div>
              <label htmlFor="s-level" className="label">Уровень образования</label>
              <select id="s-level" className="input" value={level}
                onChange={(e) => setLevel(e.target.value)}>
                {EDUCATION_LEVELS.map((l) => (<option key={l} value={l}>{l}</option>))}
              </select>
            </div>
            <div>
              <label htmlFor="s-tz" className="label">Часовой пояс</label>
              <input id="s-tz" className="input" value={timezone}
                onChange={(e) => setTimezone(e.target.value)} required />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="s-format" className="label">Формат объяснений</label>
              <select id="s-format" className="input" value={format}
                onChange={(e) => setFormat(e.target.value)}>
                {EXPLANATION_FORMATS.map((f) => (<option key={f} value={f}>{f}</option>))}
              </select>
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="s-goals" className="label">Учебные цели</label>
              <textarea id="s-goals" className="input min-h-[80px]" maxLength={2000}
                value={goals} onChange={(e) => setGoals(e.target.value)} />
            </div>
          </div>
          <button type="submit" className="btn-primary" disabled={savingProfile}>
            {savingProfile ? 'Сохраняем…' : 'Сохранить профиль'}
          </button>
        </form>
      </section>

      {/* Предметы */}
      <section className="card mt-6" aria-labelledby="s-subjects">
        <h2 id="s-subjects" className="text-lg font-semibold text-slate-900 dark:text-white">
          Мои предметы
        </h2>
        <div className="mt-4">
          <SubjectsEditor
            subjects={profile.subjects}
            primary={profile.subjects[0] ?? null}
            onSave={async (list) => {
              const updated = await api.put<string[]>('/users/me/subjects', {
                subjects: list,
                primary: list[0] ?? null,
              });
              setProfile({ ...profile, subjects: updated });
              if (user) setUser({ ...user });
            }}
          />
        </div>
      </section>

      {/* Безопасность */}
      <section className="card mt-6" aria-labelledby="s-security">
        <h2 id="s-security" className="text-lg font-semibold text-slate-900 dark:text-white">
          Смена пароля
        </h2>
        {pwdMessage && (
          <p className="mt-2 text-sm text-emerald-600 dark:text-emerald-400" role="status">{pwdMessage}</p>
        )}
        {pwdError && (
          <p className="mt-2 text-sm text-red-600 dark:text-red-400" role="alert">{pwdError}</p>
        )}
        <form onSubmit={changePassword} className="mt-4 grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="s-cur" className="label">Текущий пароль</label>
            <input id="s-cur" type="password" autoComplete="current-password"
              className="input" value={curPwd} onChange={(e) => setCurPwd(e.target.value)} required />
          </div>
          <div>
            <label htmlFor="s-new" className="label">Новый пароль</label>
            <input id="s-new" type="password" autoComplete="new-password"
              className="input" value={newPwd} onChange={(e) => setNewPwd(e.target.value)} required />
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Минимум 8 символов: строчная и заглавная буквы, цифра.
            </p>
          </div>
          <div>
            <button type="submit" className="btn-secondary" disabled={pwdSaving}>
              {pwdSaving ? 'Меняем…' : 'Изменить пароль'}
            </button>
          </div>
        </form>
      </section>

      {/* Опасная зона */}
      <section className="card mt-6 border-red-200 dark:border-red-900" aria-labelledby="s-danger">
        <h2 id="s-danger" className="text-lg font-semibold text-red-600 dark:text-red-400">
          Удаление аккаунта
        </h2>
        <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
          Аккаунт и <strong>все связанные данные</strong> (конспекты, чаты,
          тесты, расписание, статистика) будут удалены безвозвратно.
        </p>
        {delError && (
          <p className="mt-2 text-sm text-red-600 dark:text-red-400" role="alert">{delError}</p>
        )}
        <form onSubmit={deleteAccount} className="mt-4 space-y-3">
          <div>
            <label htmlFor="s-del" className="label">Подтвердите паролем</label>
            <input id="s-del" type="password" autoComplete="current-password"
              className="input max-w-sm" value={delPwd}
              onChange={(e) => setDelPwd(e.target.value)} required />
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
            <input
              type="checkbox"
              checked={delConfirm}
              onChange={(e) => setDelConfirm(e.target.checked)}
            />
            Я понимаю, что действие необратимо
          </label>
          <button
            type="submit"
            disabled={deleting}
            className="btn bg-red-600 text-white hover:bg-red-700 disabled:opacity-60"
          >
            {deleting ? 'Удаляем…' : 'Удалить аккаунт навсегда'}
          </button>
        </form>
      </section>
    </div>
  );
}
