import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import ThemeToggle from '../components/ThemeToggle';

/**
 * Публичный layout: шапка (навигация + тема), контент, подвал
 * с честным уведомлением об использовании внешнего ИИ-сервиса.
 */
export default function PublicLayout() {
  const location = useLocation();
  const flash = (location.state as { flash?: string } | null)?.flash;

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/90 backdrop-blur dark:border-slate-800 dark:bg-slate-950/90">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
          <Link to="/" className="flex items-center gap-2 text-lg font-bold text-brand-700 dark:text-brand-400">
            <span aria-hidden="true" className="text-xl">🎓</span>
            Study AI
          </Link>

          <nav aria-label="Основная навигация" className="hidden items-center gap-1 sm:flex">
            <NavLink
              to="/"
              className={({ isActive }) =>
                `rounded-lg px-3 py-2 text-sm font-medium ${
                  isActive
                    ? 'bg-brand-50 text-brand-700 dark:bg-slate-800 dark:text-brand-400'
                    : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
                }`
              }
              end
            >
              Главная
            </NavLink>
            <NavLink
              to="/help"
              className={({ isActive }) =>
                `rounded-lg px-3 py-2 text-sm font-medium ${
                  isActive
                    ? 'bg-brand-50 text-brand-700 dark:bg-slate-800 dark:text-brand-400'
                    : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
                }`
              }
            >
              Помощь
            </NavLink>
          </nav>

          <div className="flex items-center gap-2">
            <ThemeToggle />
            <Link to="/login" className="btn-secondary hidden sm:inline-flex">
              Войти
            </Link>
            <Link to="/register" className="btn-primary">
              Регистрация
            </Link>
          </div>
        </div>

        {/* Мобильная навигация */}
        <nav
          aria-label="Мобильная навигация"
          className="flex items-center justify-between border-t border-slate-100 px-4 py-2 sm:hidden dark:border-slate-800"
        >
          <NavLink to="/" end className={({ isActive }) => `rounded-lg px-3 py-1.5 text-sm ${isActive ? 'font-semibold text-brand-700 dark:text-brand-400' : 'text-slate-600 dark:text-slate-300'}`}>
            Главная
          </NavLink>
          <NavLink to="/help" className={({ isActive }) => `rounded-lg px-3 py-1.5 text-sm ${isActive ? 'font-semibold text-brand-700 dark:text-brand-400' : 'text-slate-600 dark:text-slate-300'}`}>
            Помощь
          </NavLink>
          <NavLink to="/login" className={({ isActive }) => `rounded-lg px-3 py-1.5 text-sm ${isActive ? 'font-semibold text-brand-700 dark:text-brand-400' : 'text-slate-600 dark:text-slate-300'}`}>
            Войти
          </NavLink>
        </nav>
      </header>

      {flash && (
        <div
          role="status"
          className="border-b border-emerald-200 bg-emerald-50 px-4 py-2 text-center text-sm text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300"
        >
          {flash}
        </div>
      )}

      <main className="flex-1">
        <Outlet />
      </main>

      <footer className="border-t border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto max-w-6xl px-4 py-8 text-sm text-slate-500 dark:text-slate-400 sm:px-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <p className="font-semibold text-slate-700 dark:text-slate-200">Study AI</p>
              <p className="mt-1 max-w-md">
                Бесплатный умный онлайн-репетитор для школьников и студентов.
                Все функции сайта доступны бесплатно.
              </p>
            </div>
            <div className="max-w-md">
              <p>
                ⚠️ Учебные запросы и загружаемые задания обрабатываются
                подключённым внешним AI-сервисом. Подробнее — на{' '}
                <Link to="/help" className="font-medium text-brand-600 underline dark:text-brand-400">
                  странице «Помощь»
                </Link>
                .
              </p>
            </div>
          </div>
          <p className="mt-6 text-xs">© {new Date().getFullYear()} Study AI</p>
        </div>
      </footer>
    </div>
  );
}
