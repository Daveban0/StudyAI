import { Link } from 'react-router-dom';

/** Страница 404. */
export default function NotFoundPage() {
  return (
    <div className="mx-auto flex max-w-lg flex-col items-center px-4 py-24 text-center sm:px-6">
      <p className="text-6xl font-extrabold text-brand-600 dark:text-brand-400">404</p>
      <h1 className="mt-4 text-2xl font-bold text-slate-900 dark:text-white">
        Страница не найдена
      </h1>
      <p className="mt-2 text-slate-600 dark:text-slate-400">
        Возможно, страница была перемещена или адрес введён с ошибкой.
      </p>
      <Link to="/" className="btn-primary mt-6">
        Вернуться на главную
      </Link>
    </div>
  );
}
