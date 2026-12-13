import { Link } from 'react-router-dom';
import { useAuthStore } from '../../store/authStore';

function greeting(): string {
  const hour = new Date().getHours();
  if (hour < 5) return 'Доброй ночи';
  if (hour < 12) return 'Доброе утро';
  if (hour < 18) return 'Добрый день';
  return 'Добрый вечер';
}

const QUICK_LINKS: { to: string; icon: string; title: string; desc: string }[] = [
  {
    to: '/app/tutor',
    icon: '🤖',
    title: 'Спросить ИИ-репетитора',
    desc: 'Объяснить тему, решить задачу, получить подсказку',
  },
  {
    to: '/app/solve',
    icon: '📸',
    title: 'Решить по фото',
    desc: 'Загрузите фото задания, PDF или текстовый файл',
  },
  {
    to: '/app/notes',
    icon: '📝',
    title: 'Открыть конспекты',
    desc: 'Записи с формулами, поиском и экспортом в PDF',
  },
  {
    to: '/app/tests',
    icon: '🧠',
    title: 'Пройти тест',
    desc: 'Генерация тестов и работа над ошибками',
  },
];

/** Дашборд: приветствие, быстрый старт, прогресс целей (пустые состояния). */
export default function DashboardPage() {
  const user = useAuthStore((s) => s.user);

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white sm:text-3xl">
            {greeting()}, {user?.name ?? 'ученик'}! 👋
          </h1>
          <p className="mt-1 text-slate-600 dark:text-slate-400">
            Чем займёмся сегодня? Все функции Study AI бесплатны.
          </p>
        </div>
        {!user?.is_onboarded && (
          <Link
            to="/app/settings"
            className="mt-3 inline-flex items-center gap-2 rounded-lg border border-brand-200 bg-brand-50 px-4 py-2 text-sm font-medium text-brand-700 hover:bg-brand-100 dark:border-brand-900 dark:bg-brand-950 dark:text-brand-300 sm:mt-0"
          >
            ⚙️ Заполните профиль — настройте ИИ под себя
          </Link>
        )}
      </div>

      {/* Быстрый старт */}
      <section className="mt-8" aria-labelledby="quick-start">
        <h2 id="quick-start" className="text-lg font-semibold text-slate-900 dark:text-white">
          Быстрый старт
        </h2>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {QUICK_LINKS.map((link) => (
            <Link
              key={link.to}
              to={link.to}
              className="card transition-shadow hover:shadow-md focus-visible:outline-none"
            >
              <span className="text-3xl" aria-hidden="true">
                {link.icon}
              </span>
              <h3 className="mt-3 font-semibold text-slate-900 dark:text-white">
                {link.title}
              </h3>
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{link.desc}</p>
            </Link>
          ))}
        </div>
      </section>

      {/* Прогресс целей — аккуратное пустое состояние */}
      <section className="mt-8" aria-labelledby="goals-progress">
        <h2 id="goals-progress" className="text-lg font-semibold text-slate-900 dark:text-white">
          Прогресс целей
        </h2>
        <div className="card mt-4 border-dashed text-center">
          <p className="text-3xl" aria-hidden="true">
            🎯
          </p>
          <p className="mt-2 font-medium text-slate-900 dark:text-white">
            У вас пока нет целей
          </p>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Создайте первую учебную цель — прогресс появится здесь и в разделе
            «Мои цели».
          </p>
          <Link to="/app/goals" className="btn-secondary mt-4">
            Перейти к целям
          </Link>
        </div>
      </section>

      {/* Ближайшие задачи */}
      <section className="mt-8" aria-labelledby="upcoming">
        <h2 id="upcoming" className="text-lg font-semibold text-slate-900 dark:text-white">
          Ближайшие задачи
        </h2>
        <div className="card mt-4 border-dashed text-center">
          <p className="text-3xl" aria-hidden="true">
            📅
          </p>
          <p className="mt-2 font-medium text-slate-900 dark:text-white">
            Расписание пусто
          </p>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Добавьте уроки и задачи — напоминания придут в колокольчик уведомлений.
          </p>
          <Link to="/app/schedule" className="btn-secondary mt-4">
            Открыть расписание
          </Link>
        </div>
      </section>
    </div>
  );
}
