import { useEffect } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import PublicLayout from './layouts/PublicLayout';
import AppLayout from './layouts/AppLayout';
import LandingPage from './pages/LandingPage';
import LoginPage from './pages/LoginPage';
import RegisterPage from './pages/RegisterPage';
import HelpPage from './pages/HelpPage';
import NotFoundPage from './pages/NotFoundPage';
import ForbiddenPage from './pages/ForbiddenPage';
import DashboardPage from './pages/app/DashboardPage';
import SectionStubPage from './pages/app/SectionStubPage';
import TutorPage from './pages/app/TutorPage';
import SolvePage from './pages/app/SolvePage';
import NotesPage from './pages/app/NotesPage';
import TestsPage from './pages/app/TestsPage';
import SchedulePage from './pages/app/SchedulePage';
import StatsPage from './pages/app/StatsPage';
import GoalsPage from './pages/app/GoalsPage';
import OnboardingPage from './pages/app/OnboardingPage';
import SettingsPage from './pages/app/SettingsPage';
import SubjectsPage from './pages/app/SubjectsPage';
import { RequireAdmin, RequireAuth, RequireOnboarding } from './components/guards';
import { useAuthStore } from './store/authStore';

/**
 * Маршруты приложения.
 * Публичная часть + защищённая зона /app (этап 3+).
 */
export default function App() {
  const bootstrap = useAuthStore((s) => s.bootstrap);

  // Первичная инициализация: CSRF + проверка сессии
  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  return (
    <Routes>
      {/* Публичные страницы */}
      <Route element={<PublicLayout />}>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/help" element={<HelpPage />} />
        <Route path="/403" element={<ForbiddenPage />} />
        <Route path="/404" element={<NotFoundPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>

      {/* Онбординг (первый вход) */}
      <Route
        path="/app/onboarding"
        element={
          <RequireAuth>
            <OnboardingPage />
          </RequireAuth>
        }
      />

      {/* Личный кабинет */}
      <Route
        path="/app"
        element={
          <RequireAuth>
            <RequireOnboarding>
              <AppLayout />
            </RequireOnboarding>
          </RequireAuth>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="tutor" element={<TutorPage />} />
        <Route path="solve" element={<SolvePage />} />
        <Route path="subjects" element={<SubjectsPage />} />
        <Route path="notes" element={<NotesPage />} />
        <Route path="tests" element={<TestsPage />} />
        <Route path="schedule" element={<SchedulePage />} />
        <Route path="stats" element={<StatsPage />} />
        <Route path="goals" element={<GoalsPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="help" element={<HelpPage />} />
        <Route
          path="admin"
          element={
            <RequireAdmin>
              <SectionStubPage title="Админ-панель" icon="🛡️" stage={11} />
            </RequireAdmin>
          }
        />
        <Route path="*" element={<NotFoundPage />} />
      </Route>

      {/* После входа редирект в кабинет */}
      <Route path="/app/*" element={<Navigate to="/app" replace />} />
    </Routes>
  );
}
