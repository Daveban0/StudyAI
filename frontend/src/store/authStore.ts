import { create } from 'zustand';
import {
  api,
  clearAuthTokens,
  ensureCsrf,
  loadAuthTokens,
  setAuthTokens,
} from '../api/client';

interface AuthResponse {
  user: AuthUser;
  access_token?: string | null;
  refresh_token?: string | null;
}

export interface AuthUser {
  id: number;
  email: string;
  name: string;
  role: 'user' | 'admin';
  is_blocked: boolean;
  is_onboarded: boolean;
  created_at: string;
}

type AuthStatus = 'loading' | 'authenticated' | 'guest';

interface AuthState {
  user: AuthUser | null;
  status: AuthStatus;
  /** Первичная инициализация: токены из sessionStorage + CSRF + GET /auth/me */
  bootstrap: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (name: string, email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  setUser: (user: AuthUser | null) => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  status: 'loading',

  bootstrap: async () => {
    loadAuthTokens();
    try {
      await ensureCsrf();
      const user = await api.get<AuthUser>('/auth/me');
      set({ user, status: 'authenticated' });
    } catch {
      set({ user: null, status: 'guest' });
    }
  },

  login: async (email, password) => {
    const res = await api.post<AuthResponse>('/auth/login', {
      email: email.trim().toLowerCase(),
      password,
    });
    if (res.access_token) setAuthTokens(res.access_token, res.refresh_token ?? null);
    set({ user: res.user, status: 'authenticated' });
  },

  register: async (name, email, password) => {
    const res = await api.post<AuthResponse>('/auth/register', {
      name: name.trim(),
      email: email.trim().toLowerCase(),
      password,
    });
    // Регистрация сразу авторизует (и cookie, и токен, если cookie заблокированы)
    if (res.access_token) setAuthTokens(res.access_token, res.refresh_token ?? null);
    set({ user: res.user, status: 'authenticated' });
  },

  logout: async () => {
    try {
      await api.post('/auth/logout');
    } finally {
      clearAuthTokens();
      set({ user: null, status: 'guest' });
    }
  },

  setUser: (user) => {
    set({ user, status: user ? 'authenticated' : 'guest' });
  },
}));

// Глобальный сигнал от API-клиента: обновить сессию не удалось.
// Сбрасываем пользователя в «гость», и guard сам уводит на /login.
if (typeof window !== 'undefined') {
  window.addEventListener('sa:unauthorized', () => {
    useAuthStore.setState({ user: null, status: 'guest' });
  });
}
