import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError } from '@/lib/api';
import AiPage from './AiPage';
import { cardKind, selfSwitching, type Card, type Overview } from './server';
import WaitingPage from './WaitingPage';

vi.mock('@/lib/api', async original => ({ ...await original<typeof import('@/lib/api')>(), api: vi.fn() }));

const card = (more: Partial<Card> = {}): Card => ({
  pending_id: 'p', display_revision: 1, origin: 'mcp', locked: false, at: '2027-12-21T08:20:00+01:00', reason: '', target: 'open_windows@3', verdict: 'green',
  effects: { affected: ['c'], issues: [], protected_change: false }, comparison: { c: { before: null, after: null } }, cases: [], names: { c: 'Fenster' },
  form: { text: { name: 'Offene Fenster', help: '', diagnosis: '', unavailable: '' }, inputs: {}, outputs: {}, settings: {} }, ...more,
});
const overview = (pending: Card[], used = 0): Overview => ({
  revision: 1, versions: [], library: { tools: [], recipes: [] }, contracts: [], sources: [], drafts: [], pending, budget: { limit: 20, used, next_at: used >= 20 ? '2027-12-21T09:05:00+01:00' : null },
  access: [{ name: 'mcp', mode: 'switch', issued: true, issued_at: null, overlap_until: null }],
});

type Call = { action: string; body: Record<string, unknown> };
function server(answers: Record<string, unknown>) {
  const calls: Call[] = [];
  vi.mocked(api).mockImplementation(async (path: string, options?: { body?: unknown }) => {
    const action = path.split('/').pop()!;
    calls.push({ action, body: (options?.body ?? {}) as Record<string, unknown> });
    const answer = answers[action];
    if (answer instanceof Error) throw answer;
    return answer as never;
  });
  return calls;
}
const open = (path: string) => render(<QueryClientProvider client={new QueryClient()}><MemoryRouter initialEntries={[path]}><Routes>
  <Route path="/changes/waiting/:pendingId?/:part?" element={<WaitingPage />} />
  <Route path="/changes/ai/:requestId?/:part?" element={<AiPage />} />
  <Route path="/tools/changes/:requestId?/:part?" element={<AiPage own />} />
</Routes></MemoryRouter></QueryClientProvider>);

// Braces matter: a function returned from beforeEach would be called as cleanup.
beforeEach(() => { vi.mocked(api).mockReset(); });

describe('which decision a card asks for', () => {
  const free = overview([]).budget;
  const full = overview([], 20).budget;
  it('names the hardest obstacle first', () => {
    expect(cardKind(card({ locked: true, verdict: 'failed' }), free)).toBe('locked');
    expect(cardKind(card({ failure: { code: 'x', message: 'y' } }), free)).toBe('failed');
    expect(cardKind(card({ verdict: 'incomplete', effects: { affected: [], issues: [], protected_change: true } }), free)).toBe('gaps');
    expect(cardKind(card({ effects: { affected: [], issues: [], protected_change: true } }), free)).toBe('protected');
    expect(cardKind(card({ retry_at: '2027-12-21T09:05:00+01:00' }), full)).toBe('limit');
    // The hour is over: the same card is simply ready.
    expect(cardKind(card({ retry_at: '2027-12-21T09:05:00+01:00' }), free)).toBe('ready');
  });
  it('announces self switching only with a free place and the right to switch', () => {
    expect(selfSwitching(card(), overview([card()]))).toBe(true);
    expect(selfSwitching(card(), overview([card()], 20))).toBe(false);
    expect(selfSwitching(card({ origin: 'cli' }), overview([card()]))).toBe(false);
  });
});

describe('waiting decisions', () => {
  it('activates exactly the state that was seen, once', async () => {
    const user = userEvent.setup();
    const calls = server({ list: overview([card()]), accept: { request_id: 'done' } });
    open('/changes/waiting/p');
    await user.click(await screen.findByRole('button', { name: 'Jetzt aktivieren' }));
    expect(await screen.findByRole('heading', { name: 'Aktiviert' })).toBeInTheDocument();
    const accepted = calls.filter(call => call.action === 'accept');
    expect(accepted).toHaveLength(1);
    expect(accepted[0]!.body).toMatchObject({ pending_id: 'p', display_revision: 1 });
    expect(accepted[0]!.body.request_id).toEqual(expect.any(String));
  });

  it('asks again when the effects changed meanwhile', async () => {
    const user = userEvent.setup();
    server({ list: overview([card()]), accept: { ...card({ display_revision: 2 }), previous_effects: {} } });
    open('/changes/waiting/p');
    await user.click(await screen.findByRole('button', { name: 'Jetzt aktivieren' }));
    expect(await screen.findByText('Die Folgen haben sich geändert. Sieh sie dir noch einmal an.')).toBeInTheDocument();
  });

  it('never activates a failed card and says why', async () => {
    server({ list: overview([card({ verdict: 'failed', failure: { code: 'example_mismatch', message: 'Ein Beispiel stimmt nicht.' } })]) });
    open('/changes/waiting/p');
    expect(await screen.findByRole('button', { name: 'Jetzt aktivieren' })).toBeDisabled();
    expect(screen.getByText('Ein Beispiel stimmt nicht.')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Folgen ansehen/ })).not.toBeInTheDocument();
  });

  it('rejects only after the question and states the consequence', async () => {
    const user = userEvent.setup();
    const calls = server({ list: overview([card()]), reject: { closed: true } });
    open('/changes/waiting/p');
    const reject = await screen.findByRole('button', { name: 'Ablehnen' });
    expect(screen.getByText('Dann wird die Vorbereitung verworfen. An deinem Tag ändert sich nichts.')).toBeInTheDocument();
    await user.click(reject);
    expect(calls.some(call => call.action === 'reject')).toBe(false);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Ablehnen' }));
    expect(await screen.findByRole('heading', { name: 'Abgelehnt' })).toBeInTheDocument();
  });

  it('shows the sentence of a refusal', async () => {
    const user = userEvent.setup();
    server({ list: overview([card()]), accept: new ApiError(409, 'pending_conflict', [{ code: 'pending_conflict', path: '', message: 'Die Karte hat sich geändert – öffne sie neu.' }], '') });
    open('/changes/waiting/p');
    await user.click(await screen.findByRole('button', { name: 'Jetzt aktivieren' }));
    expect(await screen.findByText('Die Karte hat sich geändert – öffne sie neu.')).toBeInTheDocument();
  });
});

describe('AI activations', () => {
  const row = (request_id: string, contracts: unknown[], more: object = {}) => ({ request_id, at: '2027-12-21T08:05:00+01:00', ai: true, by: 'mcp', prepared_by: 'mcp', reason: '', name: 'Offene Fenster', version: 3, contracts, undo: 'possible', ...more });
  const contract = (difference: unknown) => ({ id: 'c', name: 'Fenster', before: 2, after: 3, difference });
  const value = { label: 'Wartezeit', unit: 'min', before: 10, after: 15 };
  const page = (items: unknown[]) => ({ items, next_offset: null, budget: { limit: 20, used: 1, next_at: null } });

  it('lists only what a key switched', async () => {
    server({ activity: page([row('a', [contract(null)]), row('b', [contract(null)], { ai: false, by: 'ingress' })]) });
    open('/changes/ai');
    expect(await screen.findAllByRole('link', { name: /Durch KI-Zugang/ })).toHaveLength(1);
    expect(screen.getByText('Eine Änderung in der letzten Stunde')).toBeInTheDocument();
  });

  it('shows the old and new value of a simple change', async () => {
    server({ activity: page([row('a', [contract({ values: [value], parts: [] })])]) });
    open('/changes/ai/a');
    expect(await screen.findByRole('heading', { name: '10 → 15 Minuten' })).toBeInTheDocument();
    expect(screen.getByText('Fenster · Wartezeit')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Fassungen vergleichen' })).not.toBeInTheDocument();
  });

  it('shows the versions and leads to the comparison when more changed', async () => {
    const user = userEvent.setup();
    server({ activity: page([row('a', [contract({ values: [value], parts: ['compute'] })])]) });
    open('/changes/ai/a');
    expect(await screen.findByRole('heading', { name: 'Fassung 2 → 3' })).toBeInTheDocument();
    await user.click(screen.getByRole('link', { name: 'Fassungen vergleichen' }));
    expect(await screen.findByText('Der Rechenweg ist anders.')).toBeInTheDocument();
    expect(screen.getByText('10 → 15 Minuten')).toBeInTheDocument();
  });

  it('says honestly when the old version is gone', async () => {
    server({ activity: page([row('a', [contract({ missing: true })], { undo: 'newer' })]) });
    open('/changes/ai/a');
    expect(await screen.findByText('Die frühere Fassung ist nicht mehr gespeichert. Den alten Wert kann Prisma nicht zeigen.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Zurücknehmen' })).not.toBeInTheDocument();
  });

  it('takes a change back only after showing what that does', async () => {
    const user = userEvent.setup();
    const plan = { plan_id: 'plan', plan_digest: 'digest', target: 'open_windows@2', verdict: 'green', effects: { affected: ['c'], issues: [], protected_change: false }, comparison: {}, cases: [], form: card().form };
    const calls = server({ activity: page([row('a', [contract({ values: [value], parts: [] })])]), preview: plan, rollback: { request_id: 'back' } });
    open('/changes/ai/a');
    await user.click(await screen.findByRole('button', { name: 'Zurücknehmen' }));
    const dialog = await screen.findByRole('alertdialog');
    expect(calls.some(call => call.action === 'rollback')).toBe(false);
    await user.click(within(dialog).getByRole('button', { name: 'Jetzt zurücknehmen' }));
    expect(await screen.findByText('Zurückgenommen.')).toBeInTheDocument();
    expect(calls.find(call => call.action === 'preview')!.body).toEqual({ receipt: 'a' });
    expect(calls.find(call => call.action === 'rollback')!.body).toMatchObject({ plan_id: 'plan', plan_digest: 'digest' });
  });

  it('names up to three contracts, of more the first one and their number', async () => {
    const many = (count: number) => Array.from({ length: count }, (_, index) => ({ ...contract(null), id: `c${index}`, name: `Raum ${index + 1}` }));
    server({ activity: page([row('a', many(3), { ai: false, by: 'human' }), row('b', many(13), { ai: false, by: 'human' })]) });
    open('/tools/changes');
    expect(await screen.findByText('Raum 1, Raum 2, Raum 3')).toBeVisible();
    expect(screen.getByText('Raum 1 und 12 weitere Verträge')).toBeVisible();
  });

  it('shows what you activated yourself apart from the AI, with the same way back', async () => {
    const own = row('b', [contract({ values: [value], parts: [] })], { ai: false, by: 'human', prepared_by: 'human', name: 'Tonne rausstellen' });
    server({ activity: page([row('a', [contract({ values: [value], parts: [] })]), own]) });
    open('/tools/changes');
    expect(await screen.findByText(/„Tonne rausstellen“ · Fassung 3/)).toBeVisible();
    expect(screen.getAllByRole('link').filter(link => link.getAttribute('href')?.startsWith('/tools/changes/')).map(link => link.getAttribute('href'))).toEqual(['/tools/changes/b']);
    cleanup();
    open('/tools/changes/b');
    expect(await screen.findByRole('heading', { name: 'Von dir aktiviert' })).toBeVisible();
    expect(screen.getByRole('button', { name: 'Zurücknehmen' })).toBeEnabled();
    expect(screen.queryByText('Notbremse')).toBeNull();
  });
});
