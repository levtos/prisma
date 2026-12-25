import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { WorkingDocumentProvider } from '@/features/authoring/WorkingDocument';
import LogPage from '@/features/expert/LogPage';
import { LiveProvider } from '@/lib/live-context';
import type { JsonObject } from '@/lib/json';
import { installFakeApi, reply, sampleConfig } from '../../../test/fakeApi';
import { idleLive } from '../../../test/harness';
import DraftsHome from './DraftsHome';
import VersionsHome from './VersionsHome';
import { stateSummary } from './words';

beforeEach(() => { vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(Date.parse('2026-05-04T12:00:00Z')); });
afterEach(() => { cleanup(); vi.useRealTimers(); });

const window_ = (name: string): JsonObject => ({ contract_id: 'window', type_id: 'opening.single_contact', type_version: 1, enabled: true, display_name: name, inputs: [], parameters: {} });
const human = { kind: 'ingress', role: 'admin' };
/** Stored whole until state 13; since then only single changes, as in a real household. */
function mount(ui: ReactNode, events: JsonObject[] = []) {
  const api = installFakeApi();
  const active = { revision: 15, checksum: 'x', created_at: '2026-05-04T08:05:00Z', config: sampleConfig({ contracts: [window_('Fenster im Bad')] }) };
  api.revisions.push(active);
  api.routes.push(
    { match: /^registry\/revisions$/, respond: () => reply(200, [{ revision: 13, checksum: 'y', created_at: '2026-04-20T10:00:00Z', actor: human, config: sampleConfig() }]) },
    { match: /^registry\/adopted$/, respond: () => reply(200, { collections: { contracts: ['contract_id'] }, catalogs: {}, versions: [
      { revision: 15, at: '2026-05-04T08:05:00Z', actor: human, objects: [{ collection: 'contracts', key: 'window', before: window_('Fenster'), after: window_('Fenster im Bad') }] },
      { revision: 14, at: '2026-05-03T16:00:00Z', actor: { kind: 'token', role: 'admin' }, objects: [{ collection: 'contracts', key: 'window', before: null, after: window_('Fenster') }] },
    ] }) },
    { match: /^history\/query\/diagnostics/, respond: () => reply(200, { items: events, next_cursor: null }) },
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><LiveProvider store={idleLive()}><MemoryRouter><WorkingDocumentProvider>{ui}</WorkingDocumentProvider></MemoryRouter></LiveProvider></QueryClientProvider>);
}
const rows = () => screen.getAllByRole('link').map(link => link.textContent);

it('lists every adopted state with time, content and author', async () => {
  mount(<VersionsHome />);
  await screen.findByText(/gilt jetzt/);
  expect(rows()).toEqual(expect.arrayContaining([
    'Heute um 10:05 UhrFenster geändert · in Prisma geändert · gilt jetzt',
    'Gestern um 18:00 UhrFenster hinzugefügt · über einen Zugangsschlüssel',
    '20. April um 12:00 UhrErster Stand · in Prisma geändert',
  ]));
});

it('shows changes saved without a draft as adopted', async () => {
  mount(<DraftsHome />);
  const done = (await screen.findByRole('heading', { name: 'Erledigt' })).closest('section')!;
  expect(await within(done).findByText('Fenster geändert')).toBeVisible();
  expect(done).toHaveTextContent('Heute um 10:05 Uhr übernommen · in Prisma geändert');
  expect(screen.queryByText('Noch nichts übernommen.')).toBeNull();
  expect(document.body).not.toHaveTextContent('Zeit unbekannt');
});

it('writes every change into the log, each once and never as "unbekannt"', async () => {
  mount(<LogPage />, [
    { id: 'a', operation: 'activate', revision: 13, at: '2026-04-20T10:00:00Z', actor: human },
    { id: 'b', operation: 'history_care', at: '2026-05-04T09:00:00Z', actor: human },
    { id: 'c', operation: 'something_new', at: '2026-05-04T09:30:00Z', actor: { kind: 'internal', role: 'system' } },
    { id: 'd', operation: 'manual_restart', contract_id: 'window', at: '2026-05-04T10:00:00Z', actor: { kind: 'token', role: 'operator' } },
  ]);
  await screen.findByText(/Verlauf aufgeräumt/);
  const main = document.body.textContent!;
  expect(main.match(/12:00 Uhr · Ablauf von Hand neu gestartet: Fenster im Bad|11:30 Uhr · Etwas an Prisma geändert|11:00 Uhr · Verlauf aufgeräumt|10:05 Uhr · Fenster geändert/g)).toHaveLength(4);
  expect(main.match(/Erster Stand/g)).toHaveLength(1);
  expect(main).not.toMatch(/unbekannt|something_new|operator/);
});

it('says that the contracts stay the same when only a tool or blueprint became usable', () => {
  const state = (revision: number, kind: string) => ({ revision, checksum: String(revision), created_at: '2026-05-04T08:05:00Z', actor: { kind, role: 'admin' }, config: sampleConfig() });
  expect(stateSummary(state(2, 'extension'), state(1, 'ingress'), [])).toBe('Deine Verträge bleiben gleich');
  expect(stateSummary(state(2, 'ingress'), state(1, 'ingress'), [])).toBe('Nichts geändert');
});
