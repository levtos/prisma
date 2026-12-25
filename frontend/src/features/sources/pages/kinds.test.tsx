import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { expect, it, vi } from 'vitest';
import type { SaveRequest } from '@/features/authoring/useSave';
import { installFakeApi, reply } from '../../../../test/fakeApi';
import { KindPage } from './FreshnessPages';

const seen = vi.hoisted(() => ({ requests: [] as unknown[] }));
vi.mock('@/features/authoring/useSave', () => ({ useSave: () => ({ review: (request: unknown) => seen.requests.push(request), dialog: null }) }));
vi.mock('./useSources', () => {
  const rows = [['window', 'Fenster im Bad', true], ['door', 'Tür im Flur', true], ['odd', 'Eigene Zahl', true], ['calendar', 'Feiertage', false]] as const;
  const freshness = { mode: 'event_stateful', future_tolerance_s: 1 };
  return { useSources: () => ({ loading: false, items: rows.map(([id, name, openKind]) => ({ id, name, openKind })), config: { config_schema_version: 5, sources: rows.map(([source_id]) => ({ source_id, freshness_selection: { kind: 'own', rule: freshness } })) } }) };
});
const kinds = [{ sensor_kind: 'contact', display_name: 'Kontakt' }, { sensor_kind: 'other', display_name: 'Sonstiges' }];

it('takes every proposal with one click, keeps the unclear one open and lets you change each', async () => {
  const fake = installFakeApi();
  fake.routes.push({ match: /^registry\/freshness\/proposals/, respond: () => reply(200, { sensor_kinds: kinds, metadata_available: true, proposals: { window: { sensor_kind: 'contact', basis: 'reading' }, door: { sensor_kind: 'contact', basis: 'use' }, odd: { sensor_kind: null, basis: 'uncertain' } } }) });
  const user = userEvent.setup();
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><KindPage /></MemoryRouter></QueryClientProvider>);
  expect(await screen.findByText('Für 2 von 3 Quellen habe ich einen Vorschlag.')).toBeVisible();
  expect(screen.getByRole('combobox', { name: 'Eigene Zahl' })).toHaveDisplayValue('Noch offen lassen'); expect(screen.queryByText('Feiertage')).toBeNull();
  await user.selectOptions(screen.getByRole('combobox', { name: 'Tür im Flur' }), 'Sonstiges');
  await user.click(screen.getByRole('button', { name: '2 Arten übernehmen' }));
  const request = seen.requests[0] as SaveRequest;
  expect(request.lines).toEqual([{ label: 'Kontakt', text: 'Fenster im Bad' }, { label: 'Sonstiges', text: 'Tür im Flur' }]);
  expect((request.config.sources as { source_id: string; sensor_kind?: string }[]).map(row => row.sensor_kind)).toEqual(['contact', 'other', undefined, undefined]);
});
