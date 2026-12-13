import { beforeEach, describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { RequireAdmin, RequireAuth } from './guards';
import { useAuthStore, AuthUser } from '../store/authStore';

const testUser: AuthUser = {
  id: 1,
  email: 'student@example.com',
  name: 'Анна',
  role: 'user',
  is_blocked: false,
  is_onboarded: false,
  created_at: '2026-12-13T00:00:00Z',
};

function renderGuard(route: string, element: React.ReactNode) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <Routes>
        <Route path="/app" element={element} />
        <Route path="/login" element={<div>LOGIN_PAGE</div>} />
        <Route path="/403" element={<div>FORBIDDEN_PAGE</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  useAuthStore.setState({ user: null, status: 'guest' });
});

describe('RequireAuth', () => {
  it('редиректит гостя на /login', () => {
    renderGuard('/app', <RequireAuth><div>PRIVATE</div></RequireAuth>);
    expect(screen.getByText('LOGIN_PAGE')).toBeInTheDocument();
    expect(screen.queryByText('PRIVATE')).not.toBeInTheDocument();
  });

  it('пропускает вошедшего пользователя', () => {
    useAuthStore.setState({ user: testUser, status: 'authenticated' });
    renderGuard('/app', <RequireAuth><div>PRIVATE</div></RequireAuth>);
    expect(screen.getByText('PRIVATE')).toBeInTheDocument();
  });
});

describe('RequireAdmin', () => {
  it('редиректит обычного пользователя на /403', () => {
    useAuthStore.setState({ user: testUser, status: 'authenticated' });
    renderGuard('/app', <RequireAdmin><div>ADMIN_AREA</div></RequireAdmin>);
    expect(screen.getByText('FORBIDDEN_PAGE')).toBeInTheDocument();
  });

  it('пропускает администратора', () => {
    useAuthStore.setState({
      user: { ...testUser, role: 'admin' },
      status: 'authenticated',
    });
    renderGuard('/app', <RequireAdmin><div>ADMIN_AREA</div></RequireAdmin>);
    expect(screen.getByText('ADMIN_AREA')).toBeInTheDocument();
  });
});
