import { useEffect, useState } from 'react';
import { api, ApiError } from '../../api/client';
import SubjectsEditor from '../../components/SubjectsEditor';

interface Profile {
  subjects: string[];
}

/** Раздел «Мои предметы»: список, добавление, выбор основного предмета. */
export default function SubjectsPage() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const p = await api.get<Profile>('/users/me/profile');
        if (!cancelled) setProfile(p);
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof ApiError ? err.message : 'Не удалось загрузить предметы.',
          );
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  if (error) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
        <div role="alert" className="card border-red-200 text-red-700 dark:border-red-900 dark:text-red-300">
          {error}
        </div>
      </div>
    );
  }

  if (!profile) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
        <div className="card animate-pulse" aria-busy="true" aria-label="Загрузка" />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
      <h1 className="text-2xl font-bold text-slate-900 dark:text-white">📚 Мои предметы</h1>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
        Выберите предметы — они будут использоваться в чате с ИИ, тестах и
        конспектах. Основной предмет отмечен ★.
      </p>

      <section className="card mt-6">
        {profile.subjects.length === 0 && (
          <p className="mb-4 rounded-lg border border-dashed border-slate-300 px-4 py-3 text-sm text-slate-600 dark:border-slate-700 dark:text-slate-400">
            Предметы пока не выбраны — отметьте хотя бы несколько, чтобы ИИ знал,
            что вам нужно.
          </p>
        )}
        <SubjectsEditor
          subjects={profile.subjects}
          primary={profile.subjects[0] ?? null}
          onSave={async (list, primary) => {
            const updated = await api.put<string[]>('/users/me/subjects', {
              subjects: list,
              primary,
            });
            setProfile({ subjects: updated });
          }}
        />
      </section>
    </div>
  );
}
