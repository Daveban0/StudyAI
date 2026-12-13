import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import MarkdownView from './MarkdownView';

describe('MarkdownView', () => {
  it('рендерит заголовки и жирный текст', () => {
    const { container } = render(
      <MarkdownView content={'## Тема\n\n**важно** и пункт'} />,
    );
    expect(screen.getByRole('heading', { level: 2 })).toHaveTextContent('Тема');
    expect(screen.getByText('важно')).toBeInTheDocument();
    expect(container.textContent).toContain('пункт');
  });

  it('рендерит формулу KaTeX без ошибок', () => {
    const { container } = render(
      <MarkdownView content={'Формула: $E = mc^2$'} />,
    );
    // KaTeX создаёт span с классом katex
    expect(container.querySelector('.katex')).not.toBeNull();
    expect(container.textContent).toContain('E');
  });

  it('НЕ рендерит сырой HTML (защита от XSS)', () => {
    const { container } = render(
      <MarkdownView content={'<img src=x onerror="alert(1)"><script>alert(2)</script>'} />,
    );
    expect(container.querySelector('img')).toBeNull();
    expect(container.querySelector('script')).toBeNull();
  });

  it('рендерит блок кода с подсветкой', () => {
    const { container } = render(
      <MarkdownView content={'```python\nprint("hi")\n```'} />,
    );
    expect(container.querySelector('pre')).not.toBeNull();
    expect(container.textContent).toContain('print');
  });
});
