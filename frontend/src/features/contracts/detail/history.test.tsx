import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { Envelope, FieldStatus } from '@/lib/types';
import { installFakeApi, reply } from '../../../../test/fakeApi';
import type { Cause, ChangePoint, HistoryChanges } from '../historyChanges';
import { changeCount, entries, stretches } from './changes';
import { AnswerBlock, TodayBlock } from './blocks';
import { ChangeList, HistoryView } from './HistoryView';
import type { Detail } from './useDetail';

const now = Date.parse('2026-05-04T12:00:00Z');
const ago = (minutes: number, seconds = 0) => new Date(now - minutes * 60_000 - seconds * 1000).toISOString();
beforeEach(() => { vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(now); });
afterEach(() => { cleanup(); vi.useRealTimers(); });

const point = (at: string, value: ChangePoint['value'], status: FieldStatus = 'valid', cause?: number, reasons: string[] = []): ChangePoint => ({ at, status, value, quality: 'healthy', reasons, cause });
const history = (points: ChangePoint[], causes: Cause[][] = [], gaps: HistoryChanges['gaps'] = []): HistoryChanges => ({ contract_id: 'synthetic.volume', since: ago(1440), until: new Date(now).toISOString(), sequence: 9, fields: { value: { points, thinned: false } }, causes, gaps });

function detailOf(typeId = 'media.homepods_class', type: 'enum' | 'number' | 'bool' = 'enum'): Detail {
  const field = { status: 'valid' as const, value: 'normal', quality: 'healthy' as const, reasons: [], evidence: [] };
  const envelope = { contract_id: 'synthetic.volume', type: { id: typeId, version: 1 }, enabled: true, available: true, contract_health: 'healthy', computed_at: ago(1), published_at: ago(1), epoch_id: 'e', publication_seq: 9, registry_revision: 1, fields: { value: field } } as unknown as Envelope;
  return {
    id: 'synthetic.volume', now, stale: false, envelope, live: null, sources: [], answers: [], types: [], inputs: {}, reporter: null, validUntil: null, refused: new Set(), rows: true, draftOnly: false,
    contract: { contract_id: 'synthetic.volume', type_id: typeId, type_version: 1 }, asked: { id: 'synthetic.volume', typeId, name: 'Lautstärke im Bad' } as Detail['asked'],
    config: { sources: [{ source_id: 'source.door', display_name: 'Tür im Flur' }, { source_id: 'source.volume', display_name: 'Lautstärke am Regler' }] } as unknown as Detail['config'],
    fields: { value: { type, required: true, physical_state: false } },
  };
}
function mount(ui: (detail: Detail) => React.ReactNode, answer: HistoryChanges, detail = detailOf()) {
  const fake = installFakeApi(); let given = answer;
  fake.routes.push({ match: /^history\/changes/, respond: () => reply(200, given) });
  fake.routes.push({ match: /^history\/days/, respond: () => reply(200, { by: 'year', items: [], condensed_until: null }) });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const page = (node: React.ReactNode) => <QueryClientProvider client={client}><MemoryRouter>{node}</MemoryRouter></QueryClientProvider>;
  const view = render(page(ui(detail)));
  return { fake, detail, show: (next: (detail: Detail) => React.ReactNode, other = detail) => view.rerender(page(next(other))), answer: (next: HistoryChanges) => { given = next; }, loads: () => fake.calls.filter(call => call.path.startsWith('history/')).filter(call => !call.path.startsWith('history/days')).length };
}

const evening = history([
  point(ago(600), 'normal', 'valid'),
  point(ago(300), null, 'not_applicable', 0),
  point(ago(240), 'boost', 'valid', 1),
  point(ago(200), null, 'unresolved', undefined),
  point(ago(199, 48), 'boost', 'valid', 1),
  point(ago(100), 'normal', 'valid', 2),
], [[{ kind: 'source', source_id: 'source.volume' }], [{ kind: 'song', title: 'Lied B', artist: 'Band B' }], [{ kind: 'song', title: 'Lied C', artist: 'Band C' }, { kind: 'source', source_id: 'source.door' }]],
[{ at: ago(150), reason: 'process_restart', until: ago(149) }]);

it('tells "no music", a restart, a short unclear moment and a new song apart', async () => {
  mount(detail => <ChangeList detail={detail} />, evening);
  await screen.findByText(/Keine Musik → Etwas lauter/);
  const rows = screen.getAllByText(/^\d\d:\d\d .*(Uhr|→)/).map(node => node.firstChild!.textContent);
  expect(rows).toEqual([
    '12:20 Uhr · Etwas lauter → Wie immer', '11:30 bis 11:31 Uhr', '10:40 Uhr · Prisma konnte es kurz nicht bestimmen', '10:00 Uhr · Keine Musik → Etwas lauter', '09:00 Uhr · Wie immer → Keine Musik', '04:00 Uhr · Wie immer',
  ]);
  expect(screen.getByText('Neues Lied: Lied C – Band C · Tür im Flur')).toBeVisible();
  expect(screen.getByText('Neues Lied: Lied B – Band B')).toBeVisible();
  expect(screen.getByText('Hier fehlen Meldungen: Prisma wurde neu gestartet.')).toBeVisible();
  // Twelve seconds without an answer, and nobody recorded why.
  expect(screen.getByText('12 Sekunden · Grund nicht aufgezeichnet')).toBeVisible();
  expect(screen.getByText('Lautstärke am Regler')).toBeVisible();
  expect(document.body.textContent).not.toMatch(/not_applicable|unresolved|normal|boost|source\./);
});

it('says the same in the history as in the list', async () => {
  mount(detail => <HistoryView detail={detail} />, evening);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: /Keine Musik/ }));
  const chosen = screen.getByRole('heading', { name: 'Gewählter Wechsel' }).closest('section')!;
  expect(chosen).toHaveTextContent('09:00 Uhr · Keine Musik');
  expect(chosen).toHaveTextContent('Vorher: Wie immer · Lautstärke am Regler');
  await user.click(screen.getByRole('button', { name: /Lücke/ }));
  expect(chosen).toHaveTextContent('Hier fehlen Meldungen: Prisma wurde neu gestartet.');
  await user.click(screen.getByRole('button', { name: /nicht bestimmen/ }));
  expect(chosen).toHaveTextContent('12 Sekunden');
  expect(chosen).not.toHaveTextContent('Hier fehlen Meldungen');
});

it('counts real changes only, not the moments without an answer', () => {
  const parts = stretches(evening, detailOf(), 'value', now - 86_400_000, now);
  expect(changeCount(parts)).toBe(3);
  expect(entries(parts).map(entry => entry.kind)).toEqual(['first', 'change', 'change', 'brief', 'gap', 'change']);
});

it('does not draw an interruption for a contract that went on answering', () => {
  const parts = stretches(history([point(ago(600), 'normal')], [], [{ at: ago(100), reason: 'ha_disconnect', until: ago(100) }]), detailOf(), 'value', now - 86_400_000, now);
  expect(parts.map(part => part.gap)).toEqual([false]);
});

it('loads each period once: other views and the way back show it at once', async () => {
  const { loads, show } = mount(detail => <HistoryView detail={detail} />, evening);
  const user = userEvent.setup();
  await screen.findByRole('button', { name: /Keine Musik/ });
  expect(loads()).toBe(1);
  await user.click(screen.getByRole('button', { name: '7 Tage' }));
  await waitFor(() => expect(loads()).toBe(2));
  show(detail => <ChangeList detail={detail} />);
  await screen.findByText(/Keine Musik → Etwas lauter/);
  await user.click(screen.getByRole('button', { name: '24 Stunden' }));
  expect(screen.getByText(/Keine Musik → Etwas lauter/)).toBeVisible();
  expect(screen.queryByRole('status')).not.toBeInTheDocument();
  await act(async () => { await Promise.resolve(); });
  expect(loads()).toBe(2);
});

it('adds a new answer at once and asks for its cause afterwards', async () => {
  const { loads, show, detail, answer } = mount(item => <ChangeList detail={item} />, evening);
  await screen.findByText(/Keine Musik → Etwas lauter/);
  const at = new Date(now + 1000).toISOString();
  const next: Detail = { ...detail, envelope: { ...detail.envelope!, publication_seq: 10, published_at: at, fields: { value: { ...detail.envelope!.fields.value!, value: 'mute' } } } };
  answer({ ...evening, until: at, sequence: 10, fields: { value: { thinned: false, points: [...evening.fields.value!.points, point(at, 'mute', 'valid', 0)] } } });
  show(item => <ChangeList detail={item} />, next);
  const row = await screen.findByText(/Wie immer → Stumm/);
  expect(loads()).toBe(1);
  expect(within(row.closest('li') ?? row.parentElement!).queryByText(/nicht aufgezeichnet/)).toBeNull();
  await waitFor(() => expect(loads()).toBe(2), { timeout: 4000 });
  await waitFor(() => expect(screen.getAllByText('Lautstärke am Regler')).toHaveLength(2));
});

it('offers a way out of a long wait instead of loading forever', async () => {
  const fake = mount(detail => <ChangeList detail={detail} />, evening);
  await screen.findByText(/Keine Musik → Etwas lauter/);
  cleanup();
  let release = () => {};
  const slow = installFakeApi(); slow.routes.push({ match: /^history\/changes/, respond: () => new Promise(resolve => { release = () => resolve(reply(200, evening)); }) });
  // A real request ends when it is aborted.
  const send = slow.fetch.getMockImplementation() as unknown as (url: string, init?: RequestInit) => Promise<Response>;
  slow.fetch.mockImplementation((url: string, init?: RequestInit) => Promise.race([send(url, init), new Promise((_, reject) => init?.signal?.addEventListener('abort', () => reject(new DOMException('', 'AbortError'))))]));
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><ChangeList detail={fake.detail} /></MemoryRouter></QueryClientProvider>);
  expect(await screen.findByText(/Das dauert gerade etwas länger/, undefined, { timeout: 4000 })).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Abbrechen' }));
  expect(await screen.findByText('Der Verlauf wurde nicht geladen.')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Noch einmal laden' }));
  await waitFor(() => expect(slow.calls.filter(call => call.path.startsWith('history/changes'))).toHaveLength(2));
  release();
  expect(await screen.findByText(/Keine Musik → Etwas lauter/)).toBeVisible();
}, 15_000);

it('lists numbers in portions and says that they are a selection', async () => {
  const points = Array.from({ length: 120 }, (_, index) => point(ago(600 - index), index));
  const many = { ...history(points), fields: { value: { points, thinned: true } } };
  mount(detail => <ChangeList detail={detail} />, many, detailOf('test.number', 'number'));
  expect(await screen.findByText(/der höchste und der niedrigste Wert sind immer dabei/)).toBeVisible();
  expect(screen.getAllByText(/→/)).toHaveLength(50);
  await userEvent.setup().click(screen.getByRole('button', { name: 'Ältere zeigen: 70' }));
  expect(screen.getAllByText(/→/)).toHaveLength(100);
});

it('never says that an answer was checked before it began', () => {
  const detail = detailOf(); const since = ago(60);
  detail.asked = { ...detail.asked, answer: 'Nein', known: true, unsure: false, since };
  detail.envelope = { ...detail.envelope!, computed_at: ago(5), fields: { value: { ...detail.envelope!.fields.value!, measured_at: ago(109) } } };
  render(<MemoryRouter><AnswerBlock detail={detail} /></MemoryRouter>);
  expect(document.body.textContent).toMatch(/13:00 Uhr.*13:55 Uhr/);
  expect(document.body.textContent).not.toContain('12:11');
});

it('says since when the history does not load, and nothing about earlier values (#345)', async () => {
  const page = mount(detail => <HistoryView detail={detail} />, evening);
  expect(await screen.findByText('Von gestern 14:00 Uhr bis jetzt')).toBeVisible();
  cleanup();
  let rows = 4; let works = false; const fake = installFakeApi();
  fake.routes.push({ match: /^history\/changes/, respond: () => works ? reply(200, { ...evening, contract_id: 'synthetic.other' }) : reply(503, { error: 'persistence_unavailable' }) },
    { match: /^history\/storage/, respond: () => reply(200, { tables: [{ name: 'contract_state_history', rows }] }) }, { match: /^history\/days/, respond: () => reply(200, { by: 'year', items: [], condensed_until: '2025-01-01T00:00:00Z' }) });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } }); const other = { ...page.detail, id: 'synthetic.other', envelope: { ...page.detail.envelope!, contract_id: 'synthetic.other' } };
  const show = (key: string) => <QueryClientProvider client={client}><MemoryRouter key={key}><HistoryView detail={other} /></MemoryRouter></QueryClientProvider>;
  const view = render(show('first'));
  expect(await screen.findByText('Der Verlauf lässt sich seit 14:00 Uhr nicht laden. Deine Aufzeichnungen sind noch da.')).toBeVisible();
  expect(document.body).not.toHaveTextContent(/Davor gibt es|bis jetzt|Gewählter Wechsel|Weitere Werte/); expect(screen.queryByRole('link', { name: /Tag/ })).toBeNull();
  // Half an hour later it still counts from the first attempt, and nobody confirms the records any more.
  rows = 0; vi.setSystemTime(now + 30 * 60_000);
  view.rerender(show('second')); await userEvent.click(await screen.findByRole('button', { name: 'Noch einmal laden' }));
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent(/^Der Verlauf lässt sich seit 14:00 Uhr nicht laden\.(Noch einmal laden)$/));
  works = true; await userEvent.click(screen.getByRole('button', { name: 'Noch einmal laden' }));
  expect(await screen.findByText('Von gestern 14:00 Uhr bis jetzt')).toBeVisible(); expect(screen.queryByRole('alert')).toBeNull();
  works = false; act(() => client.clear()); vi.setSystemTime(now + 45 * 60_000); view.rerender(show('third'));
  expect(await screen.findByText(/seit 14:45 Uhr nicht laden/)).toBeVisible();
});

it('counts tilted on its own, for a window and for all windows together (#345)', async () => {
  const window = detailOf('opening.single_contact'); window.id = 'synthetic.window'; window.contract = { ...window.contract, contract_id: window.id };
  mount(detail => <TodayBlock detail={detail} />, { ...history([point(ago(600), 'closed'), point(ago(300), 'tilted'), point(ago(240), 'closed'), point(ago(100), 'tilted')]), contract_id: window.id }, window);
  expect(await screen.findByText('Zweimal gekippt · Verlauf ansehen')).toBeVisible(); expect(document.body).not.toHaveTextContent('noch nicht offen');
});
