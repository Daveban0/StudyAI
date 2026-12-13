import { Link } from 'react-router-dom';

const FEATURES: { icon: string; title: string; description: string }[] = [
  {
    icon: '🤖',
    title: 'ИИ-репетитор',
    description:
      'Объяснение тем, решение задач пошагово, подсказки, проверка ответов и подготовка к контрольным — по 10 школьным предметам.',
  },
  {
    icon: '📸',
    title: 'Решение по фото и файлам',
    description:
      'Загрузите фотографию задания, PDF или текстовый файл — получите распознанное условие и подробное решение.',
  },
  {
    icon: '📝',
    title: 'Конспекты',
    description:
      'Редактор с формулами и Markdown, поиск по содержимому, экспорт в PDF и авто-конспекты от ИИ.',
  },
  {
    icon: '🧠',
    title: 'Тесты и тренировки',
    description:
      'Генерация тестов по предмету и теме, интерактивное прохождение и режим «Работа над ошибками».',
  },
  {
    icon: '📅',
    title: 'Расписание и напоминания',
    description:
      'Уроки, задачи, дедлайны и напоминания с учётом вашего часового пояса.',
  },
  {
    icon: '📊',
    title: 'Статистика и цели',
    description:
      'Графики прогресса, сильные и слабые темы, честный учёт времени обучения и персональные цели.',
  },
];

export default function LandingPage() {
  return (
    <div>
      {/* Hero */}
      <section className="bg-gradient-to-b from-brand-50 to-white dark:from-slate-900 dark:to-slate-950">
        <div className="mx-auto max-w-6xl px-4 py-16 text-center sm:px-6 sm:py-24">
          <p className="mb-3 inline-block rounded-full border border-brand-200 bg-white px-4 py-1 text-sm font-medium text-brand-700 dark:border-slate-700 dark:bg-slate-900 dark:text-brand-400">
            100% бесплатно · без подписок и оплат
          </p>
          <h1 className="mx-auto max-w-3xl text-4xl font-extrabold tracking-tight text-slate-900 sm:text-5xl dark:text-white">
            Study AI — ваш{' '}
            <span className="text-brand-600 dark:text-brand-400">умный репетитор</span>{' '}
            онлайн
          </h1>
          <p className="mx-auto mt-5 max-w-2xl text-lg text-slate-600 dark:text-slate-300">
            Понятные объяснения, решения задач по шагам, конспекты, тесты и
            расписание. Для школьников, студентов и всех, кто хочет учиться.
          </p>
          <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
            <Link to="/register" className="btn-primary w-full px-6 py-3 text-base sm:w-auto">
              Зарегистрироваться
            </Link>
            <Link to="/login" className="btn-secondary w-full px-6 py-3 text-base sm:w-auto">
              Войти
            </Link>
          </div>
        </div>
      </section>

      {/* Возможности */}
      <section className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
        <h2 className="text-center text-3xl font-bold text-slate-900 dark:text-white">
          Возможности
        </h2>
        <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => (
            <article key={f.title} className="card transition-shadow hover:shadow-md">
              <div className="text-3xl" aria-hidden="true">
                {f.icon}
              </div>
              <h3 className="mt-3 text-lg font-semibold text-slate-900 dark:text-white">
                {f.title}
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
                {f.description}
              </p>
            </article>
          ))}
        </div>
      </section>

      {/* Как это работает */}
      <section className="bg-slate-50 dark:bg-slate-900">
        <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
          <h2 className="text-center text-3xl font-bold text-slate-900 dark:text-white">
            Как это работает
          </h2>
          <ol className="mx-auto mt-10 grid max-w-4xl gap-6 sm:grid-cols-3">
            {[
              ['1', 'Создайте аккаунт', 'Быстрая регистрация — и открыт личный кабинет.'],
              ['2', 'Настройте профиль', 'Класс, предметы и цели — ИИ будет объяснять под вас.'],
              ['3', 'Учитесь', 'Спрашивайте, загружайте фото заданий, проходите тесты.'],
            ].map(([n, title, desc]) => (
              <li key={n} className="text-center">
                <span className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-brand-600 font-bold text-white">
                  {n}
                </span>
                <h3 className="mt-3 font-semibold text-slate-900 dark:text-white">{title}</h3>
                <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{desc}</p>
              </li>
            ))}
          </ol>
          <div className="mt-10 text-center">
            <Link to="/register" className="btn-primary px-6 py-3 text-base">
              Начать бесплатно
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
