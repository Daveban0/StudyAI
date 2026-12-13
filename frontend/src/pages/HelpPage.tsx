import { Link } from 'react-router-dom';

const FAQ: { q: string; a: string }[] = [
  {
    q: 'Это правда бесплатно?',
    a: 'Да. Все функции Study AI доступны пользователям бесплатно: без подписок, Premium-тарифов и донат-пейволлов. Для защиты сервиса от перегрузки действуют одинаковые для всех дневные и часовые лимиты запросов к ИИ.',
  },
  {
    q: 'Как обрабатываются мои запросы?',
    a: 'Ваши учебные вопросы, загруженные фото, PDF и текстовые задания отправляются подключённому внешнему AI-сервису (провайдер указывается администратором сайта). Запросы проходят только через сервер приложения — API-ключи никогда не передаются в браузер.',
  },
  {
    q: 'Какие предметы поддерживаются?',
    a: 'Математика, русский язык, литература, физика, химия, биология, история, география, информатика и английский язык.',
  },
  {
    q: 'Можно ли доверять ответам ИИ?',
    a: 'ИИ старается объяснять понятно и честно, но может ошибаться. Проверяйте важные факты по учебнику. Если модель не уверена в ответе, она прямо сообщает об этом. Решения математических задач по возможности перепроверяются автоматически.',
  },
  {
    q: 'Какие файлы можно загружать?',
    a: 'Изображения (JPG, PDF, PNG, WEBP) — для решения заданий «по фото»; документы PDF, TXT, MD — для разбора текстом. Перед обработкой из изображений удаляются метаданные (EXIF). Файлы хранятся только до завершения обработки.',
  },
  {
    q: 'Как защищены мои данные?',
    a: 'Пароли хранятся только в виде стойкого хеша, сессии защищены JWT-токенами в HttpOnly-куках. Вы можете удалить аккаунт вместе со всеми связанными данными в настройках профиля.',
  },
];

/** Страница «Помощь / О проекте»: честное описание и ответы на вопросы. */
export default function HelpPage() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <nav aria-label="Хлебные крошки" className="mb-6 text-sm text-slate-500 dark:text-slate-400">
        <Link to="/" className="hover:underline">
          Главная
        </Link>{' '}
        / Помощь
      </nav>

      <h1 className="text-3xl font-bold text-slate-900 dark:text-white">Помощь и о проекте</h1>

      <section className="card mt-6">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-white">О Study AI</h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
          Study AI — бесплатный умный онлайн-репетитор: объяснения тем, пошаговые
          решения задач, конспекты, тесты, расписание и статистика обучения.
          Сервис полностью бесплатен: подписок, Premium-функций и платёжных
          систем в нём нет.
        </p>
        <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200">
          <strong className="font-semibold">Важное уведомление об ИИ:</strong>{' '}
          учебные запросы и загружаемые задания (фото, PDF, текстовые файлы)
          обрабатываются подключённым внешним AI-сервисом. Данные отправляются
          через сервер Study AI выбранному провайдеру ИИ; API-ключи
          не передаются в браузер и не отображаются в интерфейсе. Ответы ИИ
          могут содержать неточности — проверяйте важное по учебнику.
        </div>
      </section>

      <section className="mt-8">
        <h2 className="text-xl font-bold text-slate-900 dark:text-white">Частые вопросы</h2>
        <div className="mt-4 space-y-4">
          {FAQ.map((item) => (
            <details key={item.q} className="card group">
              <summary className="cursor-pointer list-none font-medium text-slate-900 dark:text-white">
                <span className="mr-2 text-brand-600 dark:text-brand-400">▸</span>
                {item.q}
              </summary>
              <p className="mt-3 pl-6 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
                {item.a}
              </p>
            </details>
          ))}
        </div>
      </section>

      <section className="card mt-8">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
          Ограничения и лимиты
        </h2>
        <ul className="mt-2 list-inside list-disc space-y-1 text-sm text-slate-600 dark:text-slate-400">
          <li>Дневные и часовые лимиты запросов к ИИ одинаковы для всех пользователей.</li>
          <li>Максимальный размер загружаемого файла — 10 МБ.</li>
          <li>Разбор фото требует настройки vision-модели администратором; PDF и текст доступны всегда.</li>
        </ul>
      </section>

      <div className="mt-8">
        <Link to="/" className="btn-secondary">
          ← На главную
        </Link>
      </div>
    </div>
  );
}
