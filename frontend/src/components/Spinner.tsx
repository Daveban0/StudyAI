/** Индикатор загрузки (доступный с клавиатуры). */
export default function Spinner({ label = 'Загрузка…' }: { label?: string }) {
  return (
    <div
      role="status"
      aria-label={label}
      className="flex items-center justify-center gap-3 py-16 text-slate-500 dark:text-slate-400"
    >
      <span
        aria-hidden="true"
        className="h-6 w-6 animate-spin rounded-full border-2 border-brand-500 border-t-transparent"
      />
      <span className="text-sm">{label}</span>
    </div>
  );
}
