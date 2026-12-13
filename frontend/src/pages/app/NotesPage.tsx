import { useCallback, useEffect, useRef, useState } from 'react';
import { api, ApiError } from '../../api/client';
import MarkdownView from '../../components/MarkdownView';
import { SUBJECTS } from '../../utils/subjects';

interface NoteItem {
  id: number;
  title: string;
  subject: string | null;
  excerpt: string;
  updated_at: string;
}

interface NoteFull {
  id: number;
  title: string;
  content: string;
  subject: string | null;
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/** Конспекты: поиск, фильтр, редактор, ИИ-конспектирование, экспорт PDF. */
export default function NotesPage() {
  const [items, setItems] = useState<NoteItem[]>([]);
  const [search, setSearch] = useState('');
  const [subjectFilter, setSubjectFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Редактор
  const [editing, setEditing] = useState<NoteFull | null>(null);
  const [preview, setPreview] = useState(false);
  const [saving, setSaving] = useState(false);
  const [summarizing, setSummarizing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const titleRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set('search', search.trim());
      if (subjectFilter) params.set('subject', subjectFilter);
      const qs = params.toString();
      const data = await api.get<NoteItem[]>(`/notes${qs ? `?${qs}` : ''}`);
      setItems(data);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось загрузить конспекты.');
    } finally {
      setLoading(false);
    }
  }, [search, subjectFilter]);

  useEffect(() => {
    const t = setTimeout(() => void load(), search ? 300 : 0);
    return () => clearTimeout(t);
  }, [load, search]);

  const startNew = () => {
    setEditing({ id: 0, title: '', content: '', subject: '' });
    setPreview(false);
    setNotice(null);
    setError(null);
    setTimeout(() => titleRef.current?.focus(), 0);
  };

  const openNote = async (id: number) => {
    try {
      const note = await api.get<NoteFull>(`/notes/${id}`);
      setEditing(note);
      setPreview(false);
      setNotice(null);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось открыть конспект.');
    }
  };

  const save = async () => {
    if (!editing || saving) return;
    if (!editing.title.trim()) {
      setError('Укажите заголовок конспекта.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      if (editing.id === 0) {
        const created = await api.post<NoteFull>(
          '/notes',
          {
            title: editing.title,
            content: editing.content,
            subject: editing.subject || null,
          },
          {},
        );
        setEditing(created);
      } else {
        await api.patch<NoteFull>(
          `/notes/${editing.id}`,
          {
            title: editing.title,
            content: editing.content,
            subject: editing.subject || null,
          },
        );
      }
      setNotice('✓ Сохранено');
      void load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось сохранить.');
    } finally {
      setSaving(false);
    }
  };

  const remove = async (note: NoteFull | NoteItem) => {
    if (!window.confirm(`Удалить конспект «${note.title}»?`)) return;
    try {
      await api.delete(`/notes/${note.id}`, {});
      if (editing?.id === note.id) setEditing(null);
      void load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось удалить.');
    }
  };

  const summarize = async () => {
    if (!editing || summarizing) return;
    if (editing.content.trim().length < 200) {
      setError('Для конспектирования нужно минимум 200 символов текста.');
      return;
    }
    setSummarizing(true);
    setError(null);
    setNotice('ИИ составляет краткий конспект…');
    try {
      const result = await api.post<{ title: string; content: string }>(
        '/notes/summarize',
        { text: editing.content },
        {},
      );
      setEditing({
        ...editing,
        title: editing.title || result.title,
        content: result.content,
      });
      setNotice('✓ Краткий конспект готов — проверьте и сохраните.');
    } catch (err) {
      setNotice(null);
      setError(err instanceof ApiError ? err.message : 'Не удалось составить конспект.');
    } finally {
      setSummarizing(false);
    }
  };

  const exportPdf = async (note: NoteFull | NoteItem) => {
    try {
      const blob = await api.requestBlob(`/notes/${note.id}/export-pdf`, 'POST');
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `note-${note.id}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось экспортировать PDF.');
    }
  };

  // ---------- Режим редактора ----------
  if (editing) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
        <div className="flex items-center justify-between gap-2">
          <button
            type="button"
            className="btn-secondary"
            onClick={() => setEditing(null)}
          >
            ← К списку
          </button>
          <div className="flex gap-2">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setPreview((v) => !v)}
            >
              {preview ? '✏️ Редактировать' : '👁 Предпросмотр'}
            </button>
            {editing.id > 0 && (
              <>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => void exportPdf(editing)}
                >
                  ⬇ PDF
                </button>
                <button
                  type="button"
                  className="btn bg-red-600 text-white hover:bg-red-700"
                  onClick={() => void remove(editing)}
                >
                  Удалить
                </button>
              </>
            )}
          </div>
        </div>

        {error && (
          <div role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300">
            {error}
          </div>
        )}
        {notice && (
          <div role="status" className="mt-3 rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-sm text-sky-800 dark:border-sky-900 dark:bg-sky-950 dark:text-sky-300">
            {notice}
          </div>
        )}

        <div className="mt-4 space-y-4">
          <div>
            <label htmlFor="note-title" className="label">Заголовок</label>
            <input
              id="note-title"
              ref={titleRef}
              className="input"
              value={editing.title}
              onChange={(e) => setEditing({ ...editing, title: e.target.value })}
              maxLength={200}
              placeholder="Например: Тема 5 — Кинематика"
            />
          </div>
          <div>
            <label htmlFor="note-subject" className="label">Предмет</label>
            <select
              id="note-subject"
              className="input capitalize"
              value={editing.subject ?? ''}
              onChange={(e) => setEditing({ ...editing, subject: e.target.value })}
            >
              <option value="">Без предмета</option>
              {SUBJECTS.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>

          <div>
            <div className="mb-1 flex items-center justify-between">
              <label htmlFor="note-content" className="label mb-0">
                Содержание (Markdown, LaTeX)
              </label>
              <button
                type="button"
                className="text-sm text-brand-600 hover:underline disabled:opacity-50 dark:text-brand-400"
                onClick={() => void summarize()}
                disabled={summarizing}
              >
                {summarizing ? '⏳ Составляю…' : '🪄 Сделать краткий конспект'}
              </button>
            </div>
            {preview ? (
              <div className="card min-h-[16rem]">
                <MarkdownView content={editing.content || '_Пусто_'} />
              </div>
            ) : (
              <textarea
                id="note-content"
                className="input min-h-[16rem] font-mono text-[13px]"
                value={editing.content}
                onChange={(e) => setEditing({ ...editing, content: e.target.value })}
                placeholder={'## Раздел\n\nТекст конспекта…\n\nФормула: $E = mc^2$'}
              />
            )}
          </div>

          <div className="flex gap-2">
            <button
              type="button"
              className="btn-primary"
              onClick={() => void save()}
              disabled={saving}
            >
              {saving ? 'Сохранение…' : '💾 Сохранить'}
            </button>
            <button type="button" className="btn-secondary" onClick={() => setEditing(null)}>
              Отмена
            </button>
          </div>
        </div>
      </div>
    );
  }

  // ---------- Список ----------
  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
          📝 Конспекты
        </h1>
        <button type="button" className="btn-primary" onClick={startNew}>
          ＋ Новый конспект
        </button>
      </div>

      <div className="mt-4 flex flex-col gap-2 sm:flex-row">
        <label htmlFor="notes-search" className="sr-only">Поиск</label>
        <input
          id="notes-search"
          className="input flex-1"
          placeholder="Поиск по заголовку и содержанию…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <label htmlFor="notes-subject" className="sr-only">Предмет</label>
        <select
          id="notes-subject"
          className="input sm:w-48"
          value={subjectFilter}
          onChange={(e) => setSubjectFilter(e.target.value)}
        >
          <option value="">Все предметы</option>
          {SUBJECTS.map((s) => (
            <option key={s} value={s} className="capitalize">{s}</option>
          ))}
        </select>
      </div>

      {error && (
        <div role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300">
          {error}
        </div>
      )}

      {loading ? (
        <p className="mt-8 text-center text-slate-500 dark:text-slate-400">Загрузка…</p>
      ) : items.length === 0 ? (
        <div className="mt-12 text-center">
          <div className="text-4xl" aria-hidden="true">🗒</div>
          <p className="mt-2 font-medium text-slate-900 dark:text-white">
            {search || subjectFilter ? 'Ничего не найдено' : 'Конспектов пока нет'}
          </p>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            {search || subjectFilter
              ? 'Попробуйте изменить запрос.'
              : 'Создайте первый — или сохраните ответ ИИ из чата репетитора.'}
          </p>
        </div>
      ) : (
        <ul className="mt-4 space-y-3">
          {items.map((note) => (
            <li key={note.id} className="card transition hover:shadow-md">
              <div className="flex items-start justify-between gap-3">
                <button
                  type="button"
                  className="min-w-0 flex-1 text-left"
                  onClick={() => void openNote(note.id)}
                >
                  <span className="block truncate font-semibold text-slate-900 dark:text-white">
                    {note.title}
                  </span>
                  <span className="mt-0.5 block truncate text-sm text-slate-500 dark:text-slate-400">
                    {note.excerpt || 'Пустой конспект'}
                  </span>
                  <span className="mt-1 block text-xs text-slate-400 dark:text-slate-500">
                    {note.subject ? `${note.subject} · ` : ''}
                    {formatDate(note.updated_at)}
                  </span>
                </button>
                <div className="flex shrink-0 gap-1">
                  <button
                    type="button"
                    className="btn-secondary !px-2 !py-1 text-xs"
                    onClick={() => void exportPdf(note)}
                    aria-label={`Скачать PDF: ${note.title}`}
                  >
                    ⬇ PDF
                  </button>
                  <button
                    type="button"
                    className="btn-secondary !px-2 !py-1 text-xs"
                    onClick={() => void remove(note)}
                    aria-label={`Удалить: ${note.title}`}
                  >
                    🗑
                  </button>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
