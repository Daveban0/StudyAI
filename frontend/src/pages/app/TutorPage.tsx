import {
  FormEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from 'react';
import { api, ApiError } from '../../api/client';
import { streamApi, StreamEvent } from '../../api/stream';
import MarkdownView from '../../components/MarkdownView';
import { SUBJECTS } from '../../utils/subjects';

interface Session {
  id: number;
  title: string;
  subject: string | null;
  mode: string | null;
  message_count: number;
}

interface Message {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  model_name: string | null;
}

const MODES: { value: string; label: string; hint: string }[] = [
  { value: 'explain', label: 'Объяснить тему', hint: 'Разобрать тему простыми словами' },
  { value: 'solve', label: 'Решить задачу', hint: 'Пошаговое решение с формулами' },
  { value: 'hint', label: 'Дать подсказку', hint: 'Без готового ответа — только направление' },
  { value: 'check', label: 'Проверить ответ', hint: 'Найти и объяснить ошибки' },
  { value: 'prep', label: 'К контрольной', hint: 'Конспект и вопросы для самопроверки' },
];

/** ИИ-репетитор: диалоги, режимы, SSE-стриминг, Markdown + KaTeX. */
export default function TutorPage() {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [mode, setMode] = useState('explain');
  const [subject, setSubject] = useState('');
  const [streaming, setStreaming] = useState(false);
  const [streamText, setStreamText] = useState('');
  const [notice, setNotice] = useState<{ kind: 'error' | 'info'; text: string } | null>(null);
  const [sessionsOpen, setSessionsOpen] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  // Сохранение ответа ИИ в конспект
  const [saveNote, setSaveNote] = useState<{ content: string } | null>(null);
  const [noteList, setNoteList] = useState<
    { id: number; title: string }[]
  >([]);
  const [saveMode, setSaveMode] = useState<'new' | 'existing'>('new');
  const [noteTitle, setNoteTitle] = useState('');
  const [noteTarget, setNoteTarget] = useState<number | ''>('');
  const [noteSubject, setNoteSubject] = useState('');
  const [savingNote, setSavingNote] = useState(false);

  const loadSessions = useCallback(async () => {
    try {
      const items = await api.get<Session[]>('/chats/sessions');
      setSessions(items);
    } catch (err) {
      setNotice({
        kind: 'error',
        text: err instanceof ApiError ? err.message : 'Не удалось загрузить диалоги.',
      });
    }
  }, []);

  useEffect(() => {
    void loadSessions();
  }, [loadSessions]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streamText]);

  const openSession = async (id: number) => {
    setActiveId(id);
    setSessionsOpen(false);
    setNotice(null);
    try {
      const data = await api.get<{ items: Message[] }>(
        `/chats/sessions/${id}/messages`,
      );
      setMessages(data.items);
    } catch (err) {
      setNotice({
        kind: 'error',
        text: err instanceof ApiError ? err.message : 'Не удалось загрузить историю.',
      });
    }
  };

  const createSession = async () => {
    try {
      const s = await api.post<Session>(
        '/chats/sessions',
        { title: 'Новый диалог', subject: subject || null, mode },
        {},
      );
      setSessions((prev) => [{ ...s, message_count: 0 }, ...prev]);
      setActiveId(s.id);
      setMessages([]);
      setNotice(null);
      return s.id;
    } catch (err) {
      setNotice({
        kind: 'error',
        text: err instanceof ApiError ? err.message : 'Не удалось создать диалог.',
      });
      return null;
    }
  };

  const deleteSession = async (id: number) => {
    if (!window.confirm('Удалить диалог со всей историей?')) return;
    try {
      await api.delete(`/chats/sessions/${id}`);
      setSessions((prev) => prev.filter((s) => s.id !== id));
      if (activeId === id) {
        setActiveId(null);
        setMessages([]);
      }
    } catch (err) {
      setNotice({
        kind: 'error',
        text: err instanceof ApiError ? err.message : 'Не удалось удалить диалог.',
      });
    }
  };

  const clearHistory = async () => {
    if (activeId === null) return;
    if (!window.confirm('Очистить историю этого диалога?')) return;
    try {
      await api.delete(`/chats/sessions/${activeId}/messages`);
      setMessages([]);
    } catch (err) {
      setNotice({
        kind: 'error',
        text: err instanceof ApiError ? err.message : 'Не удалось очистить историю.',
      });
    }
  };

  const send = async (e: FormEvent) => {
    e.preventDefault();
    const content = input.trim();
    if (!content || streaming) return;

    setNotice(null);
    setInput('');

    // Гарантируем наличие диалога
    let sessionId = activeId;
    if (sessionId === null) {
      sessionId = await createSession();
      if (sessionId === null) return;
    }

    const userMsg: Message = {
      id: Date.now(),
      role: 'user',
      content,
      model_name: null,
    };
    setMessages((prev) => [...prev, userMsg]);
    setStreaming(true);
    setStreamText('');

    const controller = new AbortController();
    abortRef.current = controller;

    let acc = '';
    let failed = false;

    try {
      await streamApi.post(
        `/chats/sessions/${sessionId}/messages`,
        { content, mode, subject: subject || null },
        {
          signal: controller.signal,
          onEvent: (event: StreamEvent) => {
            if (event.type === 'delta' && event.text) {
              acc += event.text;
              setStreamText(acc);
            } else if (event.type === 'math_warning' && event.detail) {
              setNotice({ kind: 'info', text: `🧮 ${event.detail}` });
            } else if (event.type === 'error') {
              failed = true;
              setNotice({ kind: 'error', text: event.detail || 'Ошибка ИИ.' });
            } else if (event.type === 'done') {
              setMessages((prev) => [
                ...prev,
                {
                  id: event.message?.id ?? Date.now() + 1,
                  role: 'assistant',
                  content: event.message?.content ?? acc,
                  model_name: event.message?.model_name ?? null,
                },
              ]);
              acc = '';
              setStreamText('');
            }
          },
        },
      );
      // Если поток завершился без done (обрыв) — сохраняем накопленное
      if (acc && !failed) {
        setMessages((prev) => [
          ...prev,
          { id: Date.now() + 2, role: 'assistant', content: acc, model_name: null },
        ]);
        setStreamText('');
      }
      void loadSessions();
    } catch (err) {
      if ((err as Error).name === 'AbortError') {
        setNotice({ kind: 'info', text: 'Генерация остановлена.' });
        if (acc) {
          setMessages((prev) => [
            ...prev,
            { id: Date.now() + 3, role: 'assistant', content: acc, model_name: null },
          ]);
          setStreamText('');
        }
      } else {
        setNotice({
          kind: 'error',
          text: err instanceof ApiError ? err.message : 'Не удалось получить ответ.',
        });
        if (acc) {
          setMessages((prev) => [
            ...prev,
            { id: Date.now() + 4, role: 'assistant', content: acc, model_name: null },
          ]);
          setStreamText('');
        }
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  };

  const stop = () => {
    abortRef.current?.abort();
  };

  const openSaveNote = async (content: string) => {
    setSaveNote({ content });
    setSaveMode('new');
    setNoteTitle('');
    setNoteTarget('');
    try {
      const items = await api.get<{ id: number; title: string }[]>('/notes');
      setNoteList(items);
    } catch {
      setNoteList([]);
    }
  };

  const saveToNote = async () => {
    if (!saveNote || savingNote) return;
    setSavingNote(true);
    try {
      if (saveMode === 'new') {
        const title =
          noteTitle.trim() ||
          `Из чата: ${saveNote.content.slice(0, 40).replace(/\s+/g, ' ')}…`;
        await api.post(
          '/notes',
          {
            title,
            content: saveNote.content,
            subject: noteSubject || null,
          },
          {},
        );
      } else {
        if (noteTarget === '') {
          setNotice({ kind: 'error', text: 'Выберите конспект.' });
          return;
        }
        await api.patch(`/notes/${noteTarget}`, {
          content: saveNote.content,
          append: true,
        });
      }
      setSaveNote(null);
      setNotice({ kind: 'info', text: '📝 Сохранено в конспекты ✓' });
      setTimeout(
        () => setNotice((n) => (n?.text?.includes('конспект') ? null : n)),
        3000,
      );
    } catch (err) {
      setNotice({
        kind: 'error',
        text: err instanceof ApiError ? err.message : 'Не удалось сохранить.',
      });
    } finally {
      setSavingNote(false);
    }
  };

  const copyMessage = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setNotice({ kind: 'info', text: 'Скопировано ✓' });
      setTimeout(() => setNotice((n) => (n?.text === 'Скопировано ✓' ? null : n)), 2000);
    } catch {
      setNotice({ kind: 'error', text: 'Не удалось скопировать.' });
    }
  };

  const activeMode = MODES.find((m) => m.value === mode) ?? MODES[0];

  return (
    <div className="flex h-[calc(100vh-4rem)] min-h-[500px]">
      {/* Список диалогов */}
      <aside
        className={`${
          sessionsOpen ? 'flex' : 'hidden'
        } absolute inset-y-16 left-0 z-30 w-72 flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 md:relative md:inset-auto md:flex md:w-72`}
      >
        <div className="border-b border-slate-100 p-3 dark:border-slate-800">
          <button type="button" onClick={() => void createSession()} className="btn-primary w-full">
            ＋ Новый диалог
          </button>
        </div>
        <ul className="flex-1 overflow-y-auto p-2">
          {sessions.length === 0 && (
            <li className="px-3 py-6 text-center text-sm text-slate-500 dark:text-slate-400">
              Диалогов пока нет. Задайте первый вопрос!
            </li>
          )}
          {sessions.map((s) => (
            <li key={s.id} className="group relative">
              <button
                type="button"
                onClick={() => void openSession(s.id)}
                className={`w-full rounded-lg px-3 py-2.5 pr-8 text-left text-sm ${
                  activeId === s.id
                    ? 'bg-brand-50 font-medium text-brand-700 dark:bg-slate-800 dark:text-brand-400'
                    : 'text-slate-700 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800'
                }`}
              >
                <span className="block truncate">{s.title}</span>
                <span className="mt-0.5 block text-xs text-slate-400 dark:text-slate-500">
                  {s.subject ?? 'без предмета'} · {s.message_count} сообщ.
                </span>
              </button>
              <button
                type="button"
                aria-label={`Удалить диалог ${s.title}`}
                onClick={() => void deleteSession(s.id)}
                className="absolute right-2 top-1/2 hidden -translate-y-1/2 rounded p-1 text-slate-400 hover:text-red-600 group-hover:block dark:hover:text-red-400"
              >
                ✕
              </button>
            </li>
          ))}
        </ul>
      </aside>

      {/* Область чата */}
      <section className="flex min-w-0 flex-1 flex-col bg-slate-50 dark:bg-slate-950">
        {/* Панель управления */}
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-white px-4 py-2.5 dark:border-slate-800 dark:bg-slate-900">
          <button
            type="button"
            className="btn-secondary md:hidden"
            onClick={() => setSessionsOpen((v) => !v)}
            aria-label="Показать диалоги"
          >
            ☰
          </button>
          <label className="sr-only" htmlFor="chat-mode">Режим</label>
          <select
            id="chat-mode"
            className="input max-w-[13rem]"
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            title={activeMode.hint}
          >
            {MODES.map((m) => (
              <option key={m.value} value={m.value}>
                {m.label}
              </option>
            ))}
          </select>
          <label className="sr-only" htmlFor="chat-subject">Предмет</label>
          <select
            id="chat-subject"
            className="input max-w-[11rem] capitalize"
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
          >
            <option value="">Предмет не выбран</option>
            {SUBJECTS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <span className="hidden text-xs text-slate-500 dark:text-slate-400 lg:block">
            {activeMode.hint}
          </span>
          <div className="ml-auto flex gap-2">
            <button
              type="button"
              onClick={() => void clearHistory()}
              disabled={activeId === null || streaming}
              className="btn-secondary"
            >
              Очистить историю
            </button>
          </div>
        </div>

        {/* Уведомления */}
        {notice && (
          <div
            role={notice.kind === 'error' ? 'alert' : 'status'}
            className={`mx-4 mt-3 rounded-lg px-3 py-2 text-sm ${
              notice.kind === 'error'
                ? 'border border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300'
                : 'border border-sky-200 bg-sky-50 text-sky-800 dark:border-sky-900 dark:bg-sky-950 dark:text-sky-300'
            }`}
          >
            {notice.text}
          </div>
        )}

        {/* Сообщения */}
        <div className="flex-1 overflow-y-auto px-4 py-4">
          {messages.length === 0 && !streaming && (
            <div className="mx-auto mt-10 max-w-lg text-center">
              <div className="text-5xl" aria-hidden="true">🤖</div>
              <h2 className="mt-3 text-lg font-semibold text-slate-900 dark:text-white">
                ИИ-репетитор готов помочь
              </h2>
              <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
                Выберите режим: объяснить тему, решить задачу, дать подсказку,
                проверить ответ или подготовиться к контрольной. Ответы
                поддерживают формулы и код.
              </p>
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-500">
                ⚠️ Запросы обрабатываются внешним ИИ-сервисом.
              </p>
            </div>
          )}

          <div className="mx-auto max-w-3xl space-y-4">
            {messages.map((m) => (
              <article
                key={m.id}
                className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[92%] rounded-2xl px-4 py-3 text-sm sm:max-w-[85%] ${
                    m.role === 'user'
                      ? 'bg-brand-600 text-white'
                      : 'border border-slate-200 bg-white text-slate-800 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100'
                  }`}
                >
                  {m.role === 'assistant' ? (
                    <MarkdownView content={m.content} />
                  ) : (
                    <div className="whitespace-pre-wrap break-words">{m.content}</div>
                  )}
                  {m.role === 'assistant' && (
                    <div className="mt-2 flex items-center gap-3 border-t border-slate-100 pt-2 dark:border-slate-800">
                      <button
                        type="button"
                        onClick={() => void copyMessage(m.content)}
                        className="text-xs text-slate-500 hover:text-brand-600 dark:text-slate-400 dark:hover:text-brand-400"
                      >
                        📋 Скопировать
                      </button>
                      <button
                        type="button"
                        onClick={() => void openSaveNote(m.content)}
                        className="text-xs text-slate-500 hover:text-brand-600 dark:text-slate-400 dark:hover:text-brand-400"
                      >
                        📝 В конспекты
                      </button>
                      {m.model_name && (
                        <span className="text-xs text-slate-400 dark:text-slate-500">
                          {m.model_name}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              </article>
            ))}

            {streaming && (
              <article className="flex justify-start">
                <div className="max-w-[92%] rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-800 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100 sm:max-w-[85%]">
                  {streamText ? (
                    <MarkdownView content={streamText} />
                  ) : (
                    <span className="inline-flex items-center gap-2 text-slate-500 dark:text-slate-400">
                      <span
                        aria-hidden="true"
                        className="h-4 w-4 animate-spin rounded-full border-2 border-brand-500 border-t-transparent"
                      />
                      Думаю…
                    </span>
                  )}
                </div>
              </article>
            )}
            <div ref={bottomRef} />
          </div>
        </div>

      {/* Модалка «Сохранить в конспекты» */}
      {saveNote && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Сохранить в конспекты"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          onClick={() => setSaveNote(null)}
        >
          <div
            className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
              📝 Сохранить в конспекты
            </h2>
            <div className="mt-3 space-y-3 text-sm">
              <label className="flex items-center gap-2">
                <input
                  type="radio"
                  checked={saveMode === 'new'}
                  onChange={() => setSaveMode('new')}
                />
                В новый конспект
              </label>
              {saveMode === 'new' && (
                <>
                  <label htmlFor="sn-title" className="label">Заголовок</label>
                  <input
                    id="sn-title"
                    className="input"
                    value={noteTitle}
                    onChange={(e) => setNoteTitle(e.target.value)}
                    placeholder="Заголовок (или из первых слов)"
                    maxLength={200}
                  />
                  <label htmlFor="sn-subject" className="label">Предмет</label>
                  <select
                    id="sn-subject"
                    className="input capitalize"
                    value={noteSubject}
                    onChange={(e) => setNoteSubject(e.target.value)}
                  >
                    <option value="">Без предмета</option>
                    {SUBJECTS.map((s) => (
                      <option key={s} value={s}>{s}</option>
                    ))}
                  </select>
                </>
              )}
              <label className="flex items-center gap-2">
                <input
                  type="radio"
                  checked={saveMode === 'existing'}
                  onChange={() => setSaveMode('existing')}
                />
                Добавить в существующий
              </label>
              {saveMode === 'existing' && (
                <>
                  <label htmlFor="sn-target" className="label">Конспект</label>
                  <select
                    id="sn-target"
                    className="input"
                    value={noteTarget}
                    onChange={(e) =>
                      setNoteTarget(e.target.value ? Number(e.target.value) : '')
                    }
                  >
                    <option value="">— выберите —</option>
                    {noteList.map((n) => (
                      <option key={n.id} value={n.id}>
                        {n.title}
                      </option>
                    ))}
                  </select>
                  {noteList.length === 0 && (
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      Конспектов пока нет — создайте новый.
                    </p>
                  )}
                </>
              )}
            </div>
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setSaveNote(null)}
              >
                Отмена
              </button>
              <button
                type="button"
                className="btn-primary"
                onClick={() => void saveToNote()}
                disabled={savingNote}
              >
                {savingNote ? 'Сохранение…' : 'Сохранить'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Ввод */}
      <form
        onSubmit={send}
          className="border-t border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="mx-auto flex max-w-3xl items-end gap-2">
            <label htmlFor="chat-input" className="sr-only">
              Сообщение
            </label>
            <textarea
              id="chat-input"
              className="input max-h-40 min-h-[44px] flex-1 resize-y"
              placeholder="Спросите по теме или загрузите условие задачи…"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  void send(e as unknown as FormEvent);
                }
              }}
              disabled={streaming}
              rows={1}
              maxLength={8000}
            />
            {streaming ? (
              <button type="button" onClick={stop} className="btn bg-red-600 text-white hover:bg-red-700">
                ⏹ Стоп
              </button>
            ) : (
              <button type="submit" className="btn-primary" disabled={!input.trim()}>
                Отправить
              </button>
            )}
          </div>
          <p className="mx-auto mt-1 max-w-3xl text-xs text-slate-400 dark:text-slate-500">
            Enter — отправить, Shift+Enter — новая строка. Ответы ИИ могут содержать
            неточности — проверяйте важное.
          </p>
        </form>
      </section>
    </div>
  );
}
