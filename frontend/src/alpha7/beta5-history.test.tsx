import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import { MiniHistory } from '@/features/contracts/ContractSummary';
import { useHistoryWindow, windowBounds } from '@/features/contracts/historyWindow';
import { pointsOf } from '../../test/history';
import type { FieldValue } from '@/lib/types';

const field = { status: 'valid', value: 'tilted', quality: 'healthy', reasons: [], evidence: [] } satisfies FieldValue;
const schema = { type: 'enum' as const, required: true, physical_state: true, value_catalog: ['open', 'tilted', 'closed'] };

it('shares the 24 hour or seven day selection between chart instances', () => {
  function Control({ name }: { name: string }) {
    const window = useHistoryWindow(); const bounds = windowBounds(undefined, window.hours, 0);
    return <button aria-label={name} onClick={() => window.select(window.hours === 24 ? 168 : 24)}>{bounds.until - bounds.since}</button>;
  }
  render(<><Control name="first" /><Control name="second" /></>);
  expect(screen.getByRole('button', { name: 'first' })).toHaveTextContent('86400000');
  fireEvent.click(screen.getByRole('button', { name: 'first' }));
  expect(screen.getByRole('button', { name: 'first' })).toHaveTextContent('604800000');
  expect(screen.getByRole('button', { name: 'second' })).toHaveTextContent('604800000');
  fireEvent.click(screen.getByRole('button', { name: 'second' }));
  expect(screen.getByRole('button', { name: 'first' })).toHaveTextContent('86400000');
});

it('uses schema order including unseen categories and point titles without fractional enum ticks', () => {
  render(<MiniHistory name="value" schema={schema} points={[{ at: '2026-10-24T00:00:00Z', field }]} />);
  const labels = [...screen.getByRole('img').querySelectorAll('text')].map(text => text.textContent);
  // #97 P9 replaces native titles with an immediate, keyboard-accessible tooltip
  // and requires the unknown/gap row on the value axis.
  expect(labels).toEqual(['offen', 'gekippt', 'zu', 'unbekannt / Lücke']);
  fireEvent.keyDown(screen.getByRole('img'), { key: 'Home' });
  expect(screen.getByRole('tooltip').textContent).toMatch(/gekippt.*gültig/);
  expect(screen.getByRole('img').querySelector('title')).toBeNull();
  expect(screen.queryByText('Unbekannter Zustand')).not.toBeInTheDocument();
});

it('draws enum steps, unknown gaps and fixed 24 hour bounds', () => {
  const since = Date.parse('2026-10-24T00:00:00Z');
  render(<MiniHistory name="value" schema={schema} since={since} until={since + 86400000} points={[
    { at: new Date(since + 3600000).toISOString(), field },
    { at: new Date(since + 7200000).toISOString(), field: { ...field, status: 'unknown', value: null } },
    { at: new Date(since + 10800000).toISOString(), field: { ...field, value: 'closed' } },
  ]} />);
  expect(screen.getByRole('img').querySelectorAll('polyline')).toHaveLength(2);
  expect(screen.getByRole('img').querySelector('[data-gap]')?.getAttribute('fill')).toMatch(/^url/);
  fireEvent.keyDown(screen.getByRole('img'), { key: 'End' });
  fireEvent.keyDown(screen.getByRole('img'), { key: 'ArrowLeft' });
  expect(screen.getByRole('tooltip')).toHaveTextContent('unbekannt');
  expect(screen.getByRole('img').querySelector('circle')?.getAttribute('cx')).toBe('146.25');
});

it('retains more than sixty changes and the state at the left edge', () => {
  const start = Date.parse('2026-10-24T00:00:00Z');
  const rows = Array.from({ length: 66 }, (_, index) => ({ id: String(index), contract_id: 'fixture', published_at: new Date(start + (index - 1) * 60_000).toISOString(), fields: { value: { ...field, value: index % 2 ? 'open' : 'tilted' } } }));
  expect(pointsOf(rows, 'fixture', 'value')).toHaveLength(66);
  render(<MiniHistory name="value" schema={schema} since={start} until={start + 86400000} points={pointsOf(rows, 'fixture', 'value')} />);
  expect(screen.getByRole('img').querySelectorAll('circle')).toHaveLength(65);
  fireEvent.keyDown(screen.getByRole('img'), { key: 'Home' });
  expect(screen.getByRole('tooltip')).toHaveTextContent('offen');
});
