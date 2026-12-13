import { Navigate, useLocation } from 'react-router-dom';
import { ReactNode } from 'react';
import { useAuthStore } from '../store/authStore';
import Spinner from '../components/Spinner';

/** Защита маршрутов: только для вошедших пользователей. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const status = useAuthStore((s) => s.status);
  const location = useLocation();

  if (status === 'loading') {
    return <Spinner label="Проверяем сессию…" />;
  }
  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }
  return <>{children}</>;
}

/** Онбординг: пользователь без профиля направляется на заполнение. */
export function RequireOnboarding({ children }: { children: ReactNode }) {
  const status = useAuthStore((s) => s.status);
  const user = useAuthStore((s) => s.user);
  const location = useLocation();

  if (status === 'loading') {
    return <Spinner label="Загружаем профиль…" />;
  }
  if (status === 'authenticated' && user && !user.is_onboarded) {
    return <Navigate to="/app/onboarding" replace state={{ from: location }} />;
  }
  return <>{children}</>;
}

/** Только для администраторов (роль из БД). */
export function RequireAdmin({ children }: { children: ReactNode }) {
  const status = useAuthStore((s) => s.status);
  const user = useAuthStore((s) => s.user);
  const location = useLocation();

  if (status === 'loading') {
    return <Spinner label="Проверяем права…" />;
  }
  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }
  if (user?.role !== 'admin') {
    return <Navigate to="/403" replace />;
  }
  return <>{children}</>;
}
