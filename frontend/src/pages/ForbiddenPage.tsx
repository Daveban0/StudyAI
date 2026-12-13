import { Link } from 'react-router-dom';

/** Страница 403 — нет доступа к ресурсу. */
export default function ForbiddenPage() {
  return (
    <div className="mx-auto flex max-w-lg flex-col items-center px-4 py-24 text-center sm:px-6">
      <p className="text-6xl font-extrabold text-brand-600 dark:text-brand-400">403</p>
      <h1 className="mt-4 text-2xl font-bold text-slate-900 dark:text-white">
        Доступ запрещён
      </h1>
      <p className="mt-2 text-slate-600 dark:text-slate-400">
        У вас нет прав для просмотра этой страницы. Если вы считаете, что это
        ошибка, обратитесь к администратору.
      </p>
      <Link to="/" className="btn-primary mt-6">
        Вернуться на главную
      </Link>
    </div>
  );
}
