import { FormEvent, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, ApiError } from '../api/client';

interface RegisterResponse {
  user?: { id: string; email: string };
}

/** Проверка сложности пароля (та же логика — на backend). */
function validatePassword(password: string): string | null {
  if (password.length < 8) return 'Пароль должен содержать минимум 8 символов.';
  if (!/[a-zа-яё]/.test(password)) return 'Добавьте хотя бы одну строчную букву.';
  if (!/[A-ZА-ЯЁ]/.test(password)) return 'Добавьте хотя бы одну заглавную букву.';
  if (!/\d/.test(password)) return 'Добавьте хотя бы одну цифру.';
  return null;
}

/**
 * Страница регистрации. Отправляет реальный запрос POST /api/v1/auth/register
 * (включается на этапе 3); сервер валидирует данные повторно.
 */
export default function RegisterPage() {
  const navigate = useNavigate();

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const passwordHint = useMemo(() => {
    if (!password) return null;
    return validatePassword(password);
  }, [password]);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!name.trim()) {
      setError('Укажите имя или псевдоним.');
      return;
    }
    if (!email.trim()) {
      setError('Укажите email.');
      return;
    }
    const pwdError = validatePassword(password);
    if (pwdError) {
      setError(pwdError);
      return;
    }
    if (password !== confirm) {
      setError('Пароли не совпадают.');
      return;
    }

    setLoading(true);
    try {
      await api.post<RegisterResponse>('/auth/register', {
        name: name.trim(),
        email: email.trim().toLowerCase(),
        password,
      });
      navigate('/login', {
        replace: true,
        state: { flash: 'Аккаунт создан! Теперь войдите на сайт.' },
      });
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Не удалось создать аккаунт. Попробуйте позже.',
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 py-12 sm:px-6">
      <div className="card">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
          Регистрация
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Бесплатно, без подписок и платёжных данных.
        </p>

        {error && (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
          >
            {error}
          </div>
        )}

        <form onSubmit={onSubmit} className="mt-6 space-y-4" noValidate>
          <div>
            <label htmlFor="name" className="label">
              Имя или псевдоним
            </label>
            <input
              id="name"
              name="name"
              type="text"
              autoComplete="nickname"
              required
              maxLength={50}
              className="input"
              placeholder="Аня"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="email" className="label">
              Email
            </label>
            <input
              id="email"
              name="email"
              type="email"
              autoComplete="email"
              required
              className="input"
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="password" className="label">
              Пароль
            </label>
            <input
              id="password"
              name="password"
              type="password"
              autoComplete="new-password"
              required
              className="input"
              placeholder="Минимум 8 символов"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-describedby="password-hint"
            />
            <p
              id="password-hint"
              className={`mt-1 text-xs ${
                password && !passwordHint
                  ? 'text-emerald-600 dark:text-emerald-400'
                  : 'text-slate-500 dark:text-slate-400'
              }`}
            >
              {password && !passwordHint
                ? 'Пароль достаточно сложный ✓'
                : 'Минимум 8 символов: строчная и заглавная буквы, цифра.'}
            </p>
          </div>
          <div>
            <label htmlFor="confirm" className="label">
              Повторите пароль
            </label>
            <input
              id="confirm"
              name="confirm"
              type="password"
              autoComplete="new-password"
              required
              className="input"
              placeholder="••••••••"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
            />
          </div>
          <button type="submit" className="btn-primary w-full" disabled={loading}>
            {loading ? 'Создаём аккаунт…' : 'Создать аккаунт'}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-slate-600 dark:text-slate-400">
          Уже есть аккаунт?{' '}
          <Link to="/login" className="font-medium text-brand-600 underline dark:text-brand-400">
            Войти
          </Link>
        </p>
      </div>
    </div>
  );
}
