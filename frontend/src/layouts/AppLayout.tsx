import { useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import NotificationBell from '../components/NotificationBell';
import ThemeToggle from '../components/ThemeToggle';
import { api } from '../api/client';
import { useAuthStore } from '../store/authStore';

/**
 * Честный учёт времени обучения: старт при входе, ping раз в минуту,
 * стоп при скрытии вкладки/выходе. Ошибки сети не критичны.
 */
function useStudyTracker() {
  const stoppedRef = useRef(false);
  useEffect(() => {
    stoppedRef.current = false;
    const silent = (p: Promise<unknown>) => p.catch(() => undefined);
    void silent(api.post('/study-sessions/start', {}, {}));
    const ping = window.setInterval(() => {
      void silent(api.post('/study-sessions/ping', {}, {}));
    }, 60_000);

    const stop = () => {
      if (stoppedRef.current) return;
      stoppedRef.current = true;
      void silent(api.post('/study-sessions/stop', {}, {}));
    };
    const onVisibility = () => {
      if (document.hidden) {
        stop();
      } else {
        stoppedRef.current = false;
        void silent(api.post('/study-sessions/start', {}, {}));
      }
    };
    document.addEventListener('visibilitychange', onVisibility);
    window.addEventListener('pagehide', stop);
    return () => {
      window.clearInterval(ping);
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('pagehide', stop);
      stop();
    };
  }, []);
}

interface NavItem {
  to: string;
  label: string;
  icon: string;
  adminOnly?: boolean;
}

interface NavGroup {
  title: string;
  items: NavItem[];
}

/** Полная навигация личного кабинета (спецификация §3). */
export const NAV_GROUPS: NavGroup[] = [
  {
    title: 'Обучение',
    items: [
      { to: '/app', label: 'Главная', icon: '🏠' },
      { to: '/app/tutor', label: 'ИИ-репетитор', icon: '🤖' },
      { to: '/app/solve', label: 'Решить по фото', icon: '📸' },
      { to: '/app/subjects', label: 'Мои предметы', icon: '📚' },
      { to: '/app/notes', label: 'Конспекты', icon: '📝' },
      { to: '/app/tests', label: 'Тесты и тренировки', icon: '🧠' },
    ],
  },
  {
    title: 'Организация',
    items: [
      { to: '/app/schedule', label: 'Расписание', icon: '📅' },
      { to: '/app/stats', label: 'Статистика', icon: '📊' },
      { to: '/app/goals', label: 'Мои цели', icon: '🎯' },
    ],
  },
  {
    title: 'Система',
    items: [
      { to: '/app/settings', label: 'Настройки и профиль', icon: '⚙️' },
      { to: '/app/help', label: 'Помощь', icon: 'ℹ️' },
      { to: '/app/admin', label: 'Админ-панель', icon: '🛡️', adminOnly: true },
    ],
  },
];

function NavList({ onNavigate }: { onNavigate?: () => void }) {
  const user = useAuthStore((s) => s.user);
  return (
    <nav aria-label="Меню личного кабинета" className="flex-1 overflow-y-auto px-3 py-4">
      {NAV_GROUPS.map((group) => {
        const items = group.items.filter(
          (item) => !item.adminOnly || user?.role === 'admin',
        );
        if (items.length === 0) return null;
        return (
          <div key={group.title} className="mb-5">
            <p className="px-3 pb-1 text-xs font-semibold uppercase tracking-wide text-slate-400 dark:text-slate-500">
              {group.title}
            </p>
            <ul className="space-y-1">
              {items.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.to === '/app'}
                    onClick={onNavigate}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                        isActive
                          ? 'bg-brand-600 text-white'
                          : 'text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800'
                      }`
                    }
                  >
                    <span aria-hidden="true">{item.icon}</span>
                    {item.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </nav>
  );
}

/**
 * Layout личного кабинета: боковое меню (десктоп), выдвижное меню (мобильные),
 * шапка с темой и меню пользователя.
 */
export default function AppLayout() {
  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);
  const navigate = useNavigate();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  useStudyTracker();

  // Закрытие drawer по Escape
  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setDrawerOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [drawerOpen]);

  const handleLogout = async () => {
    setMenuOpen(false);
    await logout();
    navigate('/', { replace: true, state: { flash: 'Вы вышли из аккаунта.' } });
  };

  return (
    <div className="flex min-h-screen bg-slate-50 dark:bg-slate-950">
      {/* Боковое меню — десктоп */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 lg:flex">
        <div className="flex h-16 items-center gap-2 border-b border-slate-100 px-5 dark:border-slate-800">
          <span aria-hidden="true">🎓</span>
          <span className="text-lg font-bold text-brand-700 dark:text-brand-400">
            Study AI
          </span>
        </div>
        <NavList />
      </aside>

      {/* Выдвижное меню — мобильные */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Меню">
          <div
            className="absolute inset-0 bg-black/40"
            onClick={() => setDrawerOpen(false)}
            aria-hidden="true"
          />
          <div className="absolute left-0 top-0 flex h-full w-72 flex-col bg-white shadow-xl dark:bg-slate-900">
            <div className="flex h-16 items-center justify-between border-b border-slate-100 px-5 dark:border-slate-800">
              <span className="text-lg font-bold text-brand-700 dark:text-brand-400">
                🎓 Study AI
              </span>
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                aria-label="Закрыть меню"
                className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                ✕
              </button>
            </div>
            <NavList onNavigate={() => setDrawerOpen(false)} />
          </div>
        </div>
      )}

      {/* Основная область */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-40 flex h-16 items-center justify-between gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur dark:border-slate-800 dark:bg-slate-950/90 sm:px-6">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Открыть меню"
              className="rounded-lg border border-slate-200 p-2 text-slate-600 dark:border-slate-700 dark:text-slate-300 lg:hidden"
            >
              ☰
            </button>
            <span className="truncate font-semibold text-slate-900 dark:text-white lg:hidden">
              🎓 Study AI
            </span>
          </div>

          <div className="flex items-center gap-2">
            <NotificationBell />
            <ThemeToggle />

            {/* Меню пользователя */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setMenuOpen((v) => !v)}
                aria-expanded={menuOpen}
                aria-haspopup="menu"
                className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                <span
                  aria-hidden="true"
                  className="flex h-6 w-6 items-center justify-center rounded-full bg-brand-600 text-xs font-bold text-white"
                >
                  {(user?.name ?? '·').slice(0, 1).toUpperCase()}
                </span>
                <span className="hidden max-w-[10rem] truncate sm:inline">
                  {user?.name ?? 'Профиль'}
                </span>
                <span aria-hidden="true">▾</span>
              </button>

              {menuOpen && (
                <>
                  <div
                    className="fixed inset-0 z-10"
                    onClick={() => setMenuOpen(false)}
                    aria-hidden="true"
                  />
                  <div
                    role="menu"
                    className="absolute right-0 z-20 mt-2 w-56 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-lg dark:border-slate-700 dark:bg-slate-900"
                  >
                    <div className="border-b border-slate-100 px-4 py-3 dark:border-slate-800">
                      <p className="truncate text-sm font-semibold text-slate-900 dark:text-white">
                        {user?.name}
                      </p>
                      <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                        {user?.email}
                      </p>
                    </div>
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setMenuOpen(false);
                        navigate('/app/settings');
                      }}
                      className="block w-full px-4 py-2.5 text-left text-sm text-slate-700 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800"
                    >
                      ⚙️ Профиль и настройки
                    </button>
                    <button
                      type="button"
                      role="menuitem"
                      onClick={handleLogout}
                      className="block w-full px-4 py-2.5 text-left text-sm text-red-600 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950"
                    >
                      🚪 Выйти
                    </button>
                  </div>
                </>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
