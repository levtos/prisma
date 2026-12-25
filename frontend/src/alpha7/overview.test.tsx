import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it, vi } from 'vitest';
import { Workbench } from '@/Workbench';
import { contractCounts, eventText, overviewEvents, problemAdvice } from '@/features/overview/overviewModel';
import { relativeTime } from '@/lib/format';
import type { Envelope, HistoryItem, ServiceState } from '@/lib/types';
import { installFakeApi, sampleConfig } from '../../test/fakeApi';
import { idleLive } from '../../test/harness';

const at = '2026-10-16T12:00:00Z';
const config = sampleConfig({ contracts: [
  { contract_id: 'room', display_name: 'Temperatur im Zimmer', enabled: true, type_id: 'test.boolean', type_version: 1, inputs: [] },
  { contract_id: 'off', display_name: 'Ausgeschalteter Vertrag', enabled: false, type_id: 'test.boolean', type_version: 1, inputs: [] },
] });
const envelope = (id: string, health: 'healthy' | 'degraded'): Envelope => ({ contract_id: id, contract_health: health } as Envelope);
const row = (id: string, code?: string, contract = 'room', onset = at): HistoryItem => ({ id, contract_id: contract, published_at: `2026-10-16T12:0${id}:00Z`, contract_health: code ? 'degraded' : 'healthy', fields: { value: { reasons: code ? [{ code, since: onset }] : [] } } });
beforeEach(() => { sessionStorage.clear(); localStorage.clear(); });

it('counts only enabled server health and keeps missing snapshot counts unknown', () => {
  expect(contractCounts(config, { room: envelope('room', 'degraded'), off: envelope('off', 'healthy') })).toEqual({ active: 1, healthy: 0, degraded: 1, unknown: 0, off: 1 });
  expect(contractCounts(config, {})).toMatchObject({ healthy: 0, degraded: 0, unknown: 1 });
  expect(contractCounts(config, null)).toEqual({ active: 1, healthy: null, degraded: null, unknown: null, off: 1 });
});

it('shows activation and rollback facts but leaves draft bookkeeping out', () => {
  const events = overviewEvents([
    { id: '1', operation: 'activate', at, revision: 4 },
    { id: '2', operation: 'draft_create', at, revision: 5 },
    { id: '3', operation: 'draft_delete', at, revision: 5 },
    { id: '4', operation: 'rollback', at, revision: 6 },
  ], [], []);
  expect(events).toHaveLength(2);
  expect(eventText(events[0]!, config)).toBe("Konfiguration 4 übernommen");
  expect(eventText(events[1]!, config)).toBe("Konfiguration 6 durch Zurücksetzen übernommen");
});

it('deduplicates repeated stale publications, remembers recovery and uses server onset', () => {
  const events = overviewEvents([], [row('1', 'input_stale'), row('2', 'input_stale'), row('3'), row('4', 'input_stale', 'room', '2026-10-16T12:04:00Z'), row('5', 'evaluation_error', 'room', '2026-10-16T12:05:00Z')], []);
  expect(events.map(event => event.kind)).toEqual(['contract_error', 'contract_stale', 'contract_recovered', 'contract_stale']);
  expect(events.filter(event => event.kind === 'contract_stale').map(event => event.at)).toEqual(['2026-10-16T12:04:00Z', at]);
  expect(eventText(events[1]!, config)).toBe('Temperatur im Zimmer: Wert veraltet');
});

it('reports source faults and recovery only after every affected binding reports healthy', () => {
  const obs = (id: number, binding: string, availability: string): HistoryItem => ({
    id: String(id), source_id: 'test.source', binding_id: binding, availability,
    received_at: `2026-10-16T12:0${id}:00Z`,
  });
  const events = overviewEvents([], [], [], [
    obs(1, 'a', 'unknown'), obs(2, 'b', 'unavailable'), obs(3, 'a', 'available'), obs(4, 'b', 'available'),
  ]);
  expect(events.map(event => [event.kind, event.id])).toEqual([['source_recovered', 'source-4'], ['source_error', 'source-1']]);
  expect(eventText(events[0]!, { sources: [{ source_id: 'test.source', display_name: 'Beispielquelle' }] })).toBe('Beispielquelle: Quelle wieder in Ordnung');
});

it('marks session connection observations and rejects invalid event timestamps', () => {
  const events = overviewEvents([{ id: 'bad', operation: 'activate', at: 'broken', revision: 8 }], [], [{ id: 'connection-1', at, kind: 'ha_disconnected' }]);
  expect(events).toEqual([{ id: 'connection-1', at, kind: 'ha_disconnected', session: true }]);
});

it('offers everyday explanations with a direct solution and German relative time', () => {
  const advice = problemAdvice([{ code: 'input_stale', input: 'a', since: at }], config, 'room');
  expect(advice.text).toBe('Ein benötigter Wert ist zu alt.');
  expect(advice.to).toBe('/sources/devices');
  expect(relativeTime(at, Date.parse(at) + 9 * 60_000)).toBe('vor 9 Min.');
  expect(relativeTime('broken')).toBe('Zeit unbekannt');
});

const app = (live = idleLive(), hash = '#/') => {
  window.location.hash = hash;
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Workbench onSetup={() => {}} live={live} /></QueryClientProvider>);
};
const connected = (contracts: Record<string, Envelope>, service: Partial<ServiceState> = {}) => {
  const live = idleLive();
  vi.spyOn(live, 'getSnapshot').mockReturnValue({ ...live.getSnapshot(), stale: false, connection: 'open', registryRevision: 4, contracts, service: { ready: true, publication_confirmed: true, persistence: 'available', ha: 'connected', bridge: 'connected', mqtt: 'disabled', reasons: [], ...service } });
  return live;
};
const answer = (health: 'healthy' | 'degraded', field: object): Envelope => ({ ...envelope('room', health), registry_revision: 4, type: { id: 'test.boolean', version: 1 }, fields: { value: { status: 'valid', value: true, quality: 'healthy', reasons: [], evidence: [], ...field } } } as unknown as Envelope);
const revisions = [{ revision: 4, config, checksum: 'sum', created_at: at }];

it('gives every source that causes trouble one entry with its name and no raw reason code', async () => {
  const sources = ['first', 'second', 'other'].map(name => ({ source_id: `source.${name}`, origin: 'adapter', source_type: 'boolean', display_name: `Fühler ${name}`, freshness: { mode: 'periodic_ttl', interval_s: 60 } }));
  const linked = sampleConfig({ sources, contracts: [{ contract_id: 'room', display_name: 'Temperatur im Zimmer', enabled: true, type_id: 'test.boolean', type_version: 1, inputs: [{ name: 'first', ref: 'source.first' }, { name: 'second', ref: 'source.second' }] }] });
  installFakeApi({ revisions: [{ revision: 4, config: linked, checksum: 'sum', created_at: at }] });
  app(connected({ room: answer('degraded', { status: 'unknown', value: null, reasons: ['first', 'second'].map(input => ({ code: 'input_stale', input, since: at })) }) }));
  expect(await screen.findByRole('heading', { level: 1, name: 'Zwei Dinge brauchen dich' })).toBeVisible();
  expect(screen.getByRole('heading', { name: 'Fühler first meldet sich nicht' })).toBeVisible();
  expect(screen.getByRole('heading', { name: 'Fühler second meldet sich nicht' })).toBeVisible();
  expect(screen.queryByText(/Fühler other/)).not.toBeInTheDocument();
  expect(screen.queryByText(/input_stale/)).not.toBeInTheDocument();
  expect(screen.getAllByText('Das betrifft: Temperatur im Zimmer.')).toHaveLength(2);
  expect(screen.getAllByRole('link', { name: 'Quelle prüfen' }).map(link => link.getAttribute('href'))).toEqual(['#/sources/devices?source_id=source.first', '#/sources/devices?source_id=source.second']);
});

it('counts a lost Home Assistant as one thing and names the values that stay', async () => {
  installFakeApi({ revisions });
  app(connected({ room: answer('healthy', {}) }, { ha: 'disconnected', bridge: 'unavailable', ha_disconnected_since: at, ha_unbounded_values: 3 }));
  expect(await screen.findByRole('heading', { level: 1, name: 'Eine Sache braucht dich' })).toBeVisible();
  expect(screen.getByText(/fehlt die Verbindung.*3 Werte ohne Frist gelten unverändert weiter/)).toBeVisible();
});

it('names a missing setting although the value itself is fine', async () => {
  installFakeApi({ revisions });
  app(connected({ room: answer('healthy', { configuration: { complete: false, hints: [{ code: 'activity_mapping_missing', message: 'Noch nicht zugeordnet' }] } }) }));
  expect(await screen.findByRole('heading', { name: 'Temperatur im Zimmer: Eine Angabe fehlt' })).toBeVisible();
  expect(screen.getByText('Noch nicht zugeordnet')).toBeVisible();
});

it('says that everything runs and keeps every former way out of the overview', async () => {
  const user = userEvent.setup(); const api = installFakeApi({ revisions }); api.activations.push({ revision: 4, at, operation: 'activate' });
  app(connected({ room: answer('healthy', {}) }));
  expect(await screen.findByRole('heading', { level: 1, name: 'Alles läuft' })).toBeVisible();
  const main = within(screen.getByRole('main'));
  expect(main.getAllByRole('heading', { level: 2 }).map(heading => heading.textContent).filter(text => ['Gerade bei dir', 'Tagesphase', 'Heute passiert'].includes(text ?? ''))).toEqual(['Gerade bei dir', 'Tagesphase', 'Heute passiert']);
  for (const [name, href] of [['Alle Verträge', '#/contracts/list/all'], ['Alle Ereignisse', '#/events'], ['Dateien', '#/import-export'], ['Aufträge', '#/jobs']]) expect(main.getByRole('link', { name })).toHaveAttribute('href', href);
  expect(api.calls.some(call => call.path.startsWith('history/query/activations'))).toBe(false);
  // #345: the whole day without repetitions, never the newest rows of all contracts.
  expect(api.calls.some(call => call.path.startsWith('history/events?'))).toBe(true);
  expect(api.calls.some(call => call.path.startsWith('history/query/'))).toBe(false);
  expect(api.calls.some(call => call.method === 'GET' && call.path === 'registry/drafts')).toBe(false);
  await user.click(main.getByRole('link', { name: 'Neuer Vertrag' }));
  expect(await screen.findByRole('heading', { level: 1, name: 'Neuer Vertrag' })).toBeVisible();
  expect(api.drafts.size).toBe(0);
});

it('welcomes a household without contracts instead of showing empty counters', async () => {
  installFakeApi({ revisions: [{ revision: 4, config: sampleConfig({ contracts: [] }), checksum: 'sum', created_at: at }] });
  app(connected({}));
  expect(await screen.findByRole('heading', { name: 'Willkommen bei Prisma' })).toBeVisible();
  expect(screen.queryByText('Gerade bei dir')).not.toBeInTheDocument();
});

it('checks a missing connection first and calls it an outage only when it lasts', async () => {
  installFakeApi({ revisions });
  app();
  expect(await screen.findByRole('heading', { name: 'Verbindung wird geprüft' }, { timeout: 4000 })).toBeVisible();
  expect(screen.queryByText('Keine Verbindung')).not.toBeInTheDocument();
  expect(await screen.findByRole('heading', { name: 'Keine Verbindung' }, { timeout: 9000 })).toBeVisible();
  expect(screen.getByRole('link', { name: 'Verbindung prüfen' })).toHaveAttribute('href', '#/settings/system');
}, 15_000);

it('changes the order without dragging and keeps it for the overview', async () => {
  const user = userEvent.setup(); installFakeApi({ revisions });
  app(connected({ room: answer('healthy', {}) }), '#/arrange');
  await user.click(await screen.findByRole('button', { name: 'Tagesphase nach oben' }));
  expect(screen.getByText('Tagesphase steht jetzt an Stelle 1 von 3.')).toBeInTheDocument();
  await user.click(screen.getByRole('link', { name: 'Fertig' }));
  await screen.findByRole('heading', { level: 1, name: 'Alles läuft' });
  expect([...document.querySelectorAll('[data-block]')].map(node => node.getAttribute('data-block'))).toEqual(['dayphase', 'contracts', 'events']);
});
