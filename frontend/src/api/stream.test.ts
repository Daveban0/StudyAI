import { describe, expect, it } from 'vitest';
import { extractSseEvents } from './stream';

describe('extractSseEvents', () => {
  it('извлекает события из полных блоков SSE', () => {
    const buffer =
      'data: {"type": "delta", "text": "Привет"}\n\n' +
      'data: {"type": "done", "message": {"id": 1}}\n\n';
    const { events, rest } = extractSseEvents(buffer);
    expect(events).toHaveLength(2);
    expect(events[0]).toEqual({ type: 'delta', text: 'Привет' });
    expect(events[1].type).toBe('done');
    expect(rest).toBe('');
  });

  it('оставляет неполный хвост в rest', () => {
    const buffer =
      'data: {"type": "delta", "text": "А"}\n\ndata: {"type": "del';
    const { events, rest } = extractSseEvents(buffer);
    expect(events).toHaveLength(1);
    expect(rest).toBe('data: {"type": "del');
  });

  it('игнорирует битые JSON-фрагменты', () => {
    const { events } = extractSseEvents('data: {broken\n\n: ping\n\n');
    expect(events).toHaveLength(0);
  });

  it('понимает кириллицу без \\u-escape', () => {
    const { events } = extractSseEvents(
      'data: {"type": "delta", "text": "Решаем задачу"}\n\n',
    );
    expect(events[0].text).toBe('Решаем задачу');
  });
});
