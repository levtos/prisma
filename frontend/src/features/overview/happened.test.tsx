import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { LiveProvider } from '@/lib/live-context';
import type { HistoryItem } from '@/lib/types';
import { installFakeApi, reply, sampleConfig } from '../../../test/fakeApi';
import { idleLive } from '../../../test/harness';
import { useHappened } from './useHappened';

const now = Date.parse('2026-05-04T18:00:00Z');
beforeEach(() => { vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(now); });
afterEach(() => vi.useRealTimers());

const row = (seq: number, at: string, value: string, health = 'healthy'): HistoryItem => ({ id: `${seq}:door`, contract_id: 'door', published_at: at, contract_health: health, fields: { value: { status: 'valid', value, since_at: at, reasons: [] } } });
const config = sampleConfig({ contracts: [{ contract_id: 'door', type_id: 'opening.single_contact', type_version: 1, enabled: true, display_name: 'Balkontür', inputs: [] }] });

it('tells the whole day, asks only for what is new and goes back day by day', async () => {
  const api = installFakeApi({ revisions: [{ revision: 1, config, checksum: 'sum', created_at: '2026-05-01T00:00:00Z' }] });
  const answers: Record<string, Partial<{ contracts: HistoryItem[]; edge: { contracts: HistoryItem[]; sources: HistoryItem[] }; earlier: boolean }>> = {
    '2026-05-03T22:00:00.000Z': { contracts: [row(3, '2026-05-04T06:00:00Z', 'closed'), row(2, '2026-05-04T05:59:00Z', 'open')], edge: { contracts: [row(1, '2026-05-01T09:00:00Z', 'closed')], sources: [] }, earlier: true },
    '2026-05-02T22:00:00.000Z': { earlier: true },
    '2026-05-01T22:00:00.000Z': { earlier: true },
    '2026-04-30T22:00:00.000Z': { contracts: [row(1, '2026-05-01T09:00:00Z', 'closed'), row(0, '2026-05-01T08:00:00Z', 'open')], earlier: false },
  };
  api.routes.push({ match: /^history\/events/, respond: path => {
    const wanted = new URLSearchParams(path.split('?')[1]); const since = wanted.get('since')!;
    const live = Date.parse(since) >= now ? { contracts: [row(9, '2026-05-04T18:00:20Z', 'open')], earlier: true } : answers[since];
    return reply(200, { since, until: wanted.get('until'), contracts: [], sources: [], edge: { contracts: [], sources: [] }, earlier: false, ...live });
  } });
  const client = new QueryClient(); const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}><LiveProvider store={idleLive()}>{children}</LiveProvider></QueryClientProvider>;
  const { result } = renderHook(() => useHappened(), { wrapper });
  // The state before midnight is known, so it is no event of today.
  await waitFor(() => expect(result.current.events.map(event => event.text)).toEqual(['Die Balkontür ist zu.', 'Die Balkontür ist offen.']));
  expect(result.current.more).toBe(true);
  vi.setSystemTime(now + 30_000);
  await act(async () => { await client.refetchQueries({ queryKey: ['events'] }); });
  await waitFor(() => expect(result.current.events).toHaveLength(3));
  const asked = api.calls.filter(call => call.path.startsWith('history/events'));
  expect(asked).toHaveLength(2);
  expect(Date.parse(new URLSearchParams(asked[1]!.path.split('?')[1]).get('since')!)).toBeGreaterThanOrEqual(now);
  await act(async () => { await result.current.loadMore(); });
  // Two quiet days are skipped, the next one with events is shown.
  await waitFor(() => expect(result.current.events).toHaveLength(5));
  expect(result.current.more).toBe(false);
});
