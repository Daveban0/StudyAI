import { FormEvent, useState } from 'react';
import { SUBJECTS } from '../utils/subjects';

interface Props {
  subjects: string[];
  primary?: string | null;
  onSave: (subjects: string[], primary: string | null) => Promise<void>;
  compact?: boolean;
}

/**
 * Редактор списка предметов: каталог + свои названия, выбор основного.
 * Используется на страницах «Мои предметы» и «Настройки».
 */
export default function SubjectsEditor({ subjects, primary, onSave, compact }: Props) {
  const [selected, setSelected] = useState<string[]>(subjects);
  const [currentPrimary, setCurrentPrimary] = useState<string | null>(
    primary ?? subjects[0] ?? null,
  );
  const [custom, setCustom] = useState('');
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const toggle = (name: string) => {
    setMessage(null);
    setError(null);
    setSelected((prev) =>
      prev.includes(name) ? prev.filter((s) => s !== name) : [...prev, name],
    );
  };

  const addCustom = (e: FormEvent) => {
    e.preventDefault();
    const name = custom.trim().toLowerCase();
    if (!name) return;
    if (!selected.includes(name)) {
      setSelected((prev) => [...prev, name]);
    }
    if (!currentPrimary) setCurrentPrimary(name);
    setCustom('');
  };

  const save = async () => {
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const primaryTarget =
        currentPrimary && selected.includes(currentPrimary)
          ? currentPrimary
          : selected[0] ?? null;
      await onSave(selected, primaryTarget);
      setCurrentPrimary(primaryTarget);
      setMessage('Предметы сохранены ✓');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не удалось сохранить.');
    } finally {
      setSaving(false);
    }
  };

  const all = Array.from(new Set([...SUBJECTS, ...selected]));

  return (
    <div>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Предметы">
        {all.map((name) => {
          const active = selected.includes(name);
          const isPrimary = currentPrimary === name;
          return (
            <button
              key={name}
              type="button"
              onClick={() => toggle(name)}
              aria-pressed={active}
              className={`rounded-full border px-3 py-1.5 text-sm capitalize transition-colors ${
                active
                  ? 'border-brand-600 bg-brand-600 text-white'
                  : 'border-slate-300 bg-white text-slate-600 hover:border-brand-400 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300'
              }`}
            >
              {name}
              {active && isPrimary && ' ★'}
            </button>
          );
        })}
      </div>

      <form onSubmit={addCustom} className="mt-3 flex gap-2">
        <input
          className="input max-w-xs"
          placeholder="Свой предмет…"
          value={custom}
          onChange={(e) => setCustom(e.target.value)}
          aria-label="Добавить свой предмет"
          maxLength={100}
        />
        <button type="submit" className="btn-secondary">
          Добавить
        </button>
      </form>

      {selected.length > 0 && (
        <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">
          Нажмите на активный предмет, чтобы выбрать основной (★) — просто
          нажмите ещё раз на выбранный.
        </p>
      )}

      {message && (
        <p className="mt-3 text-sm text-emerald-600 dark:text-emerald-400" role="status">
          {message}
        </p>
      )}
      {error && (
        <p className="mt-3 text-sm text-red-600 dark:text-red-400" role="alert">
          {error}
        </p>
      )}

      <button
        type="button"
        onClick={save}
        disabled={saving}
        className={`mt-4 ${compact ? 'btn-secondary' : 'btn-primary'}`}
      >
        {saving ? 'Сохраняем…' : 'Сохранить предметы'}
      </button>
    </div>
  );
}
