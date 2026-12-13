import { create } from 'zustand';
import { api, ensureCsrf } from '../api/client';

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
  /** Первичная инициализация: CSRF + GET /auth/me */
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
    try {
      await ensureCsrf();
      const user = await api.get<AuthUser>('/auth/me');
      set({ user, status: 'authenticated' });
    } catch {
      set({ user: null, status: 'guest' });
    }
  },

  login: async (email, password) => {
    const res = await api.post<{ user: AuthUser }>('/auth/login', {
      email: email.trim().toLowerCase(),
      password,
    });
    set({ user: res.user, status: 'authenticated' });
  },

  register: async (name, email, password) => {
    await api.post<{ user: AuthUser }>('/auth/register', {
      name: name.trim(),
      email: email.trim().toLowerCase(),
      password,
    });
  },

  logout: async () => {
    try {
      await api.post('/auth/logout');
    } finally {
      set({ user: null, status: 'guest' });
    }
  },

  setUser: (user) => {
    set({ user, status: user ? 'authenticated' : 'guest' });
  },
}));
