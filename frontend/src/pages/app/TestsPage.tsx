import { useCallback, useEffect, useState } from 'react';
import { api, ApiError } from '../../api/client';
import { SUBJECTS } from '../../utils/subjects';

interface QuizListItem {
  id: number;
  title: string;
  subject: string | null;
  topic: string;
  difficulty: string;
  question_count: number;
  created_at: string;
}

interface QuizQuestion {
  id: string;
  type: 'choice' | 'text';
  question: string;
  options: string[] | null;
}

interface QuizDetail extends QuizListItem {
  questions: QuizQuestion[];
}

interface QuestionReview {
  id: string;
  question: string;
  type: string;
  your_answer: string | number | null;
  correct_answer: string | number;
  correct: boolean;
  explanation: string;
  options: string[] | null;
}

interface Attempt {
  id: number;
  score: number;
  total: number;
  created_at: string;
  review?: QuestionReview[];
}

interface Template {
  id: string;
  name: string;
  subject: string;
}

const DIFFICULTY_LABELS: Record<string, string> = {
  easy: 'Лёгкий',
  medium: 'Средний',
  hard: 'Сложный',
};

type View = 'list' | 'create' | 'take' | 'result';

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function answerLabel(a: string | number | null): string {
  if (a === null || a === undefined || a === '') return '— нет ответа';
  return String(a);
}

/** Тесты: генерация ИИ, прохождение, оценка и разбор ошибок. */
export default function TestsPage() {
  const [view, setView] = useState<View>('list');
  const [quizzes, setQuizzes] = useState<QuizListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Создание
  const [templates, setTemplates] = useState<Template[]>([]);
  const [subject, setSubject] = useState('математика');
  const [topic, setTopic] = useState('');
  const [difficulty, setDifficulty] = useState('medium');
  const [count, setCount] = useState(5);
  const [template, setTemplate] = useState('');
  const [generating, setGenerating] = useState(false);

  // Прохождение
  const [quiz, setQuiz] = useState<QuizDetail | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<Attempt | null>(null);
  const [history, setHistory] = useState<Attempt[]>([]);

  const loadQuizzes = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get<QuizListItem[]>('/quizzes');
      setQuizzes(data);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось загрузить тесты.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadQuizzes();
  }, [loadQuizzes]);

  useEffect(() => {
    if (view !== 'create') return;
    (async () => {
      try {
        setTemplates(await api.get<Template[]>('/quizzes/templates'));
      } catch {
        setTemplates([]);
      }
    })();
  }, [view]);

  const generate = async () => {
    if (generating) return;
    if (topic.trim().length < 2) {
      setError('Укажите тему теста (минимум 2 символа).');
      return;
    }
    setGenerating(true);
    setError(null);
    setNotice('ИИ генерирует тест… это может занять до минуты.');
    try {
      const created = await api.post<QuizListItem>(
        '/quizzes/generate',
        {
          subject,
          topic: topic.trim(),
          difficulty,
          question_count: count,
          template: template || null,
        },
        {},
      );
      setNotice(null);
      await openQuiz(created.id);
    } catch (err) {
      setNotice(null);
      setError(err instanceof ApiError ? err.message : 'Не удалось сгенерировать тест.');
    } finally {
      setGenerating(false);
    }
  };

  const openQuiz = async (id: number) => {
    setError(null);
    setResult(null);
    setAnswers({});
    try {
      const detail = await api.get<QuizDetail>(`/quizzes/${id}`);
      setQuiz(detail);
      setView('take');
      try {
        setHistory(await api.get<Attempt[]>(`/quizzes/${id}/attempts`));
      } catch {
        setHistory([]);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось открыть тест.');
    }
  };

  const submit = async () => {
    if (!quiz || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const attempt = await api.post<Attempt>(
        `/quizzes/${quiz.id}/attempts`,
        { answers },
        {},
      );
      setResult(attempt);
      setView('result');
      setHistory((h) => [
        { id: attempt.id, score: attempt.score, total: attempt.total, created_at: new Date().toISOString() },
        ...h,
      ]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось отправить ответы.');
    } finally {
      setSubmitting(false);
    }
  };

  const removeQuiz = async (q: QuizListItem) => {
    if (!window.confirm(`Удалить тест «${q.title}»?`)) return;
    try {
      await api.delete(`/quizzes/${q.id}`, {});
      void loadQuizzes();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не удалось удалить тест.');
    }
  };

  const answeredCount = quiz
    ? quiz.questions.filter((q) => (answers[q.id] ?? '').trim() !== '').length
    : 0;

  // ====================== РЕЗУЛЬТАТ ======================
  if (view === 'result' && result && quiz) {
    const percent = Math.round((result.score / Math.max(result.total, 1)) * 100);
    const wrong = result.review?.filter((r) => !r.correct) ?? [];
    return (
      <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
          📊 Результат
        </h1>
        <div className="card mt-4 text-center">
          <p className="text-5xl font-bold text-brand-600 dark:text-brand-400">
            {percent}%
          </p>
          <p className="mt-1 text-lg text-slate-700 dark:text-slate-300">
            {result.score} из {result.total} верно
          </p>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            {quiz.title}
          </p>
        </div>

        {/* Режим разбора ошибок */}
        {wrong.length > 0 && (
          <div className="mt-6">
            <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
              🔍 Разбор ошибок ({wrong.length})
            </h2>
            <ul className="mt-3 space-y-3">
              {wrong.map((r) => (
                <li key={r.id} className="card border-l-4 border-red-400">
                  <p className="font-medium text-slate-900 dark:text-white">
                    {r.question}
                  </p>
                  <p className="mt-1 text-sm text-red-700 dark:text-red-300">
                    Ваш ответ: {answerLabel(r.your_answer)}
                  </p>
                  <p className="text-sm text-emerald-700 dark:text-emerald-300">
                    Верный ответ: {answerLabel(r.correct_answer)}
                  </p>
                  <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
                    💡 {r.explanation}
                  </p>
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="mt-4">
          <details className="card">
            <summary className="cursor-pointer font-medium text-slate-900 dark:text-white">
              Все вопросы ({result.review?.length ?? 0})
            </summary>
            <ul className="mt-3 space-y-2">
              {result.review?.map((r) => (
                <li key={r.id} className="text-sm">
                  <span aria-hidden="true">{r.correct ? '✅' : '❌'} </span>
                  <span className="text-slate-800 dark:text-slate-200">
                    {r.question}
                  </span>
                  {!r.correct && (
                    <span className="ml-1 text-slate-500 dark:text-slate-400">
                      — {answerLabel(r.correct_answer)}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </details>
        </div>

        <div className="mt-6 flex flex-wrap gap-2">
          <button
            type="button"
            className="btn-primary"
            onClick={() => void openQuiz(quiz.id)}
          >
            🔄 Пройти ещё раз
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => {
              setView('list');
              setQuiz(null);
              setResult(null);
              void loadQuizzes();
            }}
          >
            ← К списку тестов
          </button>
        </div>
      </div>
    );
  }

  // ====================== ПРОХОЖДЕНИЕ ======================
  if (view === 'take' && quiz) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
        <div className="flex items-center justify-between gap-2">
          <h1 className="text-xl font-bold text-slate-900 dark:text-white">
            {quiz.title}
          </h1>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => {
              setView('list');
              setQuiz(null);
              void loadQuizzes();
            }}
          >
            ← Выйти
          </button>
        </div>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          {quiz.subject ?? ''} · {DIFFICULTY_LABELS[quiz.difficulty] ?? quiz.difficulty} ·{' '}
          {quiz.questions.length} вопросов ·{' '}
          {answeredCount}/{quiz.questions.length} отвечено
        </p>

        {error && (
          <div role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300">
            {error}
          </div>
        )}

        <ol className="mt-4 space-y-4">
          {quiz.questions.map((q, idx) => (
            <li key={q.id} className="card">
              <p className="font-medium text-slate-900 dark:text-white">
                {idx + 1}. {q.question}
              </p>
              <div className="mt-2 space-y-1.5">
                {q.type === 'choice' && q.options ? (
                  q.options.map((opt, oi) => (
                    <label
                      key={oi}
                      className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm ${
                        answers[q.id] === String(oi)
                          ? 'border-brand-500 bg-brand-50 dark:bg-slate-800'
                          : 'border-slate-200 dark:border-slate-700'
                      }`}
                    >
                      <input
                        type="radio"
                        name={q.id}
                        checked={answers[q.id] === String(oi)}
                        onChange={() =>
                          setAnswers((a) => ({ ...a, [q.id]: String(oi) }))
                        }
                      />
                      <span>{opt}</span>
                    </label>
                  ))
                ) : (
                  <input
                    className="input"
                    placeholder="Ваш ответ…"
                    aria-label={`Ответ на вопрос ${idx + 1}`}
                    value={answers[q.id] ?? ''}
                    onChange={(e) =>
                      setAnswers((a) => ({ ...a, [q.id]: e.target.value }))
                    }
                  />
                )}
              </div>
            </li>
          ))}
        </ol>

        <div className="mt-6 flex items-center gap-3">
          <button
            type="button"
            className="btn-primary"
            onClick={() => void submit()}
            disabled={submitting}
          >
            {submitting ? 'Проверяем…' : 'Отправить на проверку'}
          </button>
          <span className="text-sm text-slate-500 dark:text-slate-400">
            {answeredCount}/{quiz.questions.length}
          </span>
        </div>

        {history.length > 0 && (
          <div className="mt-8">
            <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
              Прошлые попытки
            </h2>
            <ul className="mt-2 space-y-1 text-sm text-slate-600 dark:text-slate-400">
              {history.slice(0, 5).map((h) => (
                <li key={h.id}>
                  {formatDate(h.created_at)} — {h.score}/{h.total}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    );
  }

  // ====================== СОЗДАНИЕ ======================
  if (view === 'create') {
    return (
      <div className="mx-auto max-w-2xl px-4 py-8 sm:px-6">
        <div className="flex items-center justify-between">
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
            🧪 Новый тест
          </h1>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => setView('list')}
          >
            ← Отмена
          </button>
        </div>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          ИИ сгенерирует вопросы с вариантами ответов и объяснениями.
        </p>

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

        <div className="card mt-4 space-y-4">
          <div>
            <label htmlFor="q-subject" className="label">Предмет</label>
            <select
              id="q-subject"
              className="input capitalize"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
            >
              {SUBJECTS.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="q-topic" className="label">Тема</label>
            <input
              id="q-topic"
              className="input"
              placeholder="Например: квадратные уравнения"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              maxLength={200}
            />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="q-diff" className="label">Сложность</label>
              <select
                id="q-diff"
                className="input"
                value={difficulty}
                onChange={(e) => setDifficulty(e.target.value)}
              >
                <option value="easy">Лёгкий</option>
                <option value="medium">Средний</option>
                <option value="hard">Сложный</option>
              </select>
            </div>
            <div>
              <label htmlFor="q-count" className="label">Вопросов</label>
              <select
                id="q-count"
                className="input"
                value={count}
                onChange={(e) => setCount(Number(e.target.value))}
              >
                {[3, 5, 8, 10, 15, 20].map((n) => (
                  <option key={n} value={n}>{n}</option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label htmlFor="q-template" className="label">
              Шаблон (необязательно)
            </label>
            <select
              id="q-template"
              className="input"
              value={template}
              onChange={(e) => setTemplate(e.target.value)}
            >
              <option value="">Без шаблона</option>
              {templates.map((t) => (
                <option key={t.id} value={t.id}>{t.name}</option>
              ))}
            </select>
          </div>
          <button
            type="button"
            className="btn-primary w-full"
            onClick={() => void generate()}
            disabled={generating}
          >
            {generating ? '⏳ Генерация…' : '✨ Сгенерировать тест'}
          </button>
        </div>
      </div>
    );
  }

  // ====================== СПИСОК ======================
  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
          🧪 Тесты
        </h1>
        <button
          type="button"
          className="btn-primary"
          onClick={() => {
            setTopic('');
            setTemplate('');
            setError(null);
            setView('create');
          }}
        >
          ＋ Создать тест
        </button>
      </div>

      {error && (
        <div role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300">
          {error}
        </div>
      )}

      {loading ? (
        <p className="mt-8 text-center text-slate-500 dark:text-slate-400">Загрузка…</p>
      ) : quizzes.length === 0 ? (
        <div className="mt-12 text-center">
          <div className="text-4xl" aria-hidden="true">📝</div>
          <p className="mt-2 font-medium text-slate-900 dark:text-white">
            Тестов пока нет
          </p>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Сгенерируйте первый тест по своей теме.
          </p>
        </div>
      ) : (
        <ul className="mt-4 space-y-3">
          {quizzes.map((q) => (
            <li key={q.id} className="card transition hover:shadow-md">
              <div className="flex items-center justify-between gap-3">
                <button
                  type="button"
                  className="min-w-0 flex-1 text-left"
                  onClick={() => void openQuiz(q.id)}
                >
                  <span className="block truncate font-semibold text-slate-900 dark:text-white">
                    {q.title}
                  </span>
                  <span className="mt-0.5 block text-sm text-slate-500 dark:text-slate-400">
                    {q.subject ?? ''} · {DIFFICULTY_LABELS[q.difficulty] ?? q.difficulty} ·{' '}
                    {q.question_count} вопросов · {formatDate(q.created_at)}
                  </span>
                </button>
                <button
                  type="button"
                  className="btn-secondary !px-2 !py-1 text-xs"
                  onClick={() => void removeQuiz(q)}
                  aria-label={`Удалить тест ${q.title}`}
                >
                  🗑
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
