import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, ApiError } from '../api/client';

interface Notification {
  id: number;
  title: string;
  body: string;
  kind: string;
  link: string | null;
  is_read: boolean;
  created_at: string;
}

function timeAgo(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime();
  const min = Math.floor(diff / 60000);
  if (min < 1) return 'только что';
  if (min < 60) return `${min} мин назад`;
  const hours = Math.floor(min / 60);
  if (hours < 24) return `${hours} ч назад`;
  return `${Math.floor(hours / 24)} дн назад`;
}

/**
 * Колокольчик уведомлений: счётчик непрочитанных, выпадающий список,
 * переход по ссылке и пометка «прочитано».
 */
export default function NotificationBell() {
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<Notification[]>([]);
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  const ref = useRef<HTMLDivElement>(null);

  const loadCount = useCallback(async () => {
    try {
      const data = await api.get<{ count: number }>('/notifications/unread-count');
      setUnread(data.count);
    } catch {
      /* офлайн/гостевой — молча */
    }
  }, []);

  useEffect(() => {
    void loadCount();
    const t = setInterval(() => void loadCount(), 60_000);
    return () => clearInterval(t);
  }, [loadCount]);

  // Закрытие по клику вне
  useEffect(() => {
    if (!open) return;
    const onClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, [open]);

  const toggle = async () => {
    const next = !open;
    setOpen(next);
    if (next) {
      setLoading(true);
      try {
        setItems(await api.get<Notification[]>('/notifications?limit=20'));
      } catch {
        /* оставляем пустой список */
      } finally {
        setLoading(false);
      }
    }
  };

  const openItem = async (n: Notification) => {
    if (!n.is_read) {
      try {
        await api.post(`/notifications/${n.id}/read`, {}, {});
        setUnread((u) => Math.max(0, u - 1));
        setItems((list) =>
          list.map((x) => (x.id === n.id ? { ...x, is_read: true } : x)),
        );
      } catch (err) {
        if (!(err instanceof ApiError)) return;
      }
    }
    setOpen(false);
    if (n.link) navigate(n.link);
  };

  const readAll = async () => {
    try {
      await api.post('/notifications/read-all', {}, {});
      setUnread(0);
      setItems((list) => list.map((x) => ({ ...x, is_read: true })));
    } catch {
      /* ignore */
    }
  };

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => void toggle()}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-label={
          unread > 0
            ? `Уведомления, непрочитанных: ${unread}`
            : 'Уведомления'
        }
        className="relative rounded-lg border border-slate-200 bg-white p-2 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
      >
        🔔
        {unread > 0 && (
          <span
            aria-hidden="true"
            className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white"
          >
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Уведомления"
          className="absolute right-0 z-50 mt-2 max-h-[70vh] w-80 overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-slate-900"
        >
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3 dark:border-slate-800">
            <span className="text-sm font-semibold text-slate-900 dark:text-white">
              Уведомления
            </span>
            {unread > 0 && (
              <button
                type="button"
                onClick={() => void readAll()}
                className="text-xs text-brand-600 hover:underline dark:text-brand-400"
              >
                Прочитать все
              </button>
            )}
          </div>

          {loading ? (
            <p className="px-4 py-6 text-center text-sm text-slate-500 dark:text-slate-400">
              Загрузка…
            </p>
          ) : items.length === 0 ? (
            <p className="px-4 py-6 text-center text-sm text-slate-500 dark:text-slate-400">
              Новых уведомлений нет
            </p>
          ) : (
            <ul>
              {items.map((n) => (
                <li key={n.id}>
                  <button
                    type="button"
                    onClick={() => void openItem(n)}
                    className={`block w-full border-b border-slate-50 px-4 py-3 text-left hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800 ${
                      n.is_read ? 'opacity-60' : ''
                    }`}
                  >
                    <span className="block text-sm font-medium text-slate-900 dark:text-white">
                      {!n.is_read && (
                        <span
                          aria-hidden="true"
                          className="mr-1 inline-block h-2 w-2 rounded-full bg-brand-500"
                        />
                      )}
                      {n.title}
                    </span>
                    <span className="mt-0.5 block text-xs text-slate-600 dark:text-slate-400">
                      {n.body}
                    </span>
                    <span className="mt-1 block text-[11px] text-slate-400 dark:text-slate-500">
                      {timeAgo(n.created_at)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
