/** Каталог предметов (единый список с backend). */
export const SUBJECTS: string[] = [
  'математика',
  'русский язык',
  'литература',
  'физика',
  'химия',
  'биология',
  'история',
  'география',
  'информатика',
  'английский язык',
];

export const EDUCATION_LEVELS: string[] = [
  'начальная школа',
  'средняя школа',
  'старшая школа',
  'колледж/техникум',
  'университет',
  'самообразование',
];

export const EXPLANATION_FORMATS: string[] = [
  'просто и коротко',
  'подробно с примерами',
  'с формулами и шагами',
  'как для экзамена',
];

/** Часовой пояс браузера (с запасным вариантом). */
export function detectTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'Europe/Moscow';
  } catch {
    return 'Europe/Moscow';
  }
}
