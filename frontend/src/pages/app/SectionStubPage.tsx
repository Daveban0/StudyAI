import { Link } from 'react-router-dom';

interface Props {
  title: string;
  icon: string;
  /** Номер этапа разработки, на котором раздел станет полноценным */
  stage: number;
}

/**
 * Честная заглушка ещё не реализованного раздела (поэтапная поставка).
 * Убирается по мере прохождения этапов разработки.
 */
export default function SectionStubPage({ title, icon, stage }: Props) {
  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <nav aria-label="Хлебные крошки" className="mb-6 text-sm text-slate-500 dark:text-slate-400">
        <Link to="/app" className="hover:underline">
          Главная
        </Link>{' '}
        / {title}
      </nav>
      <div className="card text-center">
        <div className="text-5xl" aria-hidden="true">
          {icon}
        </div>
        <h1 className="mt-4 text-2xl font-bold text-slate-900 dark:text-white">{title}</h1>
        <p className="mx-auto mt-3 max-w-md text-sm leading-relaxed text-slate-600 dark:text-slate-400">
          Раздел разрабатывается и станет полностью доступным на{' '}
          <strong>{stage}-м этапе</strong> развития Study AI. Остальные функции
          сайта работают уже сейчас.
        </p>
        <Link to="/app" className="btn-primary mt-6">
          ← Вернуться на главную
        </Link>
      </div>
    </div>
  );
}
