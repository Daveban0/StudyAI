import { describe, expect, it } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import App from './App';

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

describe('App — маршрутизация', () => {
  it('рендерит лендинг на «/»', () => {
    renderAt('/');
    const main = within(screen.getByRole('main'));
    expect(
      main.getByRole('heading', { level: 1, name: /умный репетитор/i }),
    ).toBeInTheDocument();
    expect(main.getByRole('link', { name: /зарегистрироваться/i })).toBeInTheDocument();
    expect(main.getAllByRole('link', { name: /^войти$/i }).length).toBeGreaterThan(0);
  });

  it('страница «Помощь» содержит уведомление об обработке запросов внешним ИИ', () => {
    renderAt('/help');
    const main = within(screen.getByRole('main'));
    expect(
      main.getByRole('heading', { level: 1, name: /помощь и о проекте/i }),
    ).toBeInTheDocument();
    expect(main.getAllByText(/внешним AI-сервисом/i).length).toBeGreaterThan(0);
  });

  it('неизвестный маршрут показывает 404', () => {
    renderAt('/no-such-page');
    expect(
      screen.getByRole('heading', { name: /страница не найдена/i }),
    ).toBeInTheDocument();
  });

  it('отображает страницу 403 по маршруту /403', () => {
    renderAt('/403');
    expect(
      screen.getByRole('heading', { name: /доступ запрещён/i }),
    ).toBeInTheDocument();
  });
});
