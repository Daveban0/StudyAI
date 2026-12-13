import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import NotesPage from './NotesPage';
import { useAuthStore, AuthUser } from '../../store/authStore';

const user: AuthUser = {
  id: 1,
  email: 'n@example.com',
  name: 'Анна',
  role: 'user',
  is_blocked: false,
  is_onboarded: true,
  created_at: '2026-12-13T00:00:00Z',
};

const notesList = [
  {
    id: 1,
    title: 'Кинематика',
    subject: 'физика',
    excerpt: 'Скорость и ускорение',
    updated_at: '2026-12-13T09:00:00Z',
  },
];

beforeEach(() => {
  useAuthStore.setState({ user, status: 'authenticated' });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function stubFetch(list = notesList) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => ({
      ok: true,
      status: 200,
      text: async () => JSON.stringify(list),
      json: async () => list,
    })),
  );
}

describe('Конспекты', () => {
  it('загружает и показывает список конспектов', async () => {
    stubFetch();
    render(
      <MemoryRouter>
        <NotesPage />
      </MemoryRouter>,
    );
    expect(await screen.findByText('Кинематика')).toBeInTheDocument();
    expect(screen.getByText(/Скорость и ускорение/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /новый конспект/i })).toBeInTheDocument();
  });

  it('открывает редактор по кнопке «новый конспект»', async () => {
    stubFetch([]);
    render(
      <MemoryRouter>
        <NotesPage />
      </MemoryRouter>,
    );
    await screen.findByText(/конспектов пока нет/i);
    fireEvent.click(screen.getByRole('button', { name: /новый конспект/i }));
    expect(screen.getByLabelText('Заголовок')).toBeInTheDocument();
    expect(screen.getByLabelText(/Содержание/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /сохранить/i })).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /к списку/i })).toBeInTheDocument(),
    );
  });

  it('кнопка ИИ-конспектирования видна в редакторе', async () => {
    stubFetch([]);
    render(
      <MemoryRouter>
        <NotesPage />
      </MemoryRouter>,
    );
    await screen.findByText(/конспектов пока нет/i);
    fireEvent.click(screen.getByRole('button', { name: /новый конспект/i }));
    expect(
      screen.getByRole('button', { name: /краткий конспект/i }),
    ).toBeInTheDocument();
  });
});
