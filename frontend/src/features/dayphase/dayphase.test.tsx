import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it } from 'vitest';
import { Workbench } from '@/Workbench';
import { ownDays } from './ownDay';
import { draftStore, numbers, phaseOf, wallClock, weightName } from './model';
import { installFakeApi, reply, sampleConfig } from '../../../test/fakeApi';
import { LiveStore, type SocketLike } from '@/lib/live';
import { idleLive } from '../../../test/harness';

const STANDARD = [
  [110, 111, 110, 111, 126, 142, 72, 71, 142, 89, 89, 267],
  [1, 1, 1, 1.2, 1.4, 0.7, 0.7, 1, 1, 1, 2.6, 1.4],
  [188, 126, 157, 54, 54, 108, 107, 108, 354, 61, 61, 62],
];
const NAMES = ['early_morning', 'morning', 'late_morning', 'forenoon', 'midday', 'afternoon', 'late_afternoon', 'early_evening', 'evening', 'late_evening', 'early_night', 'night'];
const plan = (date = '2027-06-21') => ({
  available: true, kind: 'day', date, standard: STANDARD, sunrise: `${date}T05:15:41+02:00`, sunset: `${date}T21:33:00+02:00`, season: 0.98,
  phases: NAMES.map((phase, index) => ({ index, phase, main: 'day', start: `${date}T${String(index).padStart(2, '0')}:10:00+02:00`, end: `${date}T${String(index + 1).padStart(2, '0')}:10:00+02:00`, minutes: 60 })),
});

function setup(parameters: Record<string, number> = {}) {
  const config = sampleConfig({ contracts: [{ contract_id: 'synthetic.phase', display_name: 'Synthetic phase', type_id: 'day.phase', type_version: 2, enabled: true, parameters, inputs: [] }] });
  const fake = installFakeApi({ revisions: [{ revision: 1, checksum: 'synthetic', config, created_at: '2032-04-05T12:00:00Z' }] });
  const bodies: Record<string, unknown>[] = [];
  fake.routes.push({ match: /^day-phase\/plan$/, respond: (_path, body) => { bodies.push(body); return reply(200, body.kind === 'year' ? { available: true, kind: 'year', year: body.year, minimum_minutes: 30, days: 365, clock_changes: ['2027-03-28', '2027-10-31'], problem_count: 0, problems: [], ok: true, phases: NAMES.map(phase => ({ phase, earliest: { date: '2027-06-21', value: 300 }, latest: { date: '2027-12-21', value: 1500 }, shortest: { date: '2027-03-01', value: 40 }, longest: { date: '2027-09-01', value: 200 } })) } : plan(String(body.date ?? '2027-06-21'))); } });
  return { fake, bodies };
}
function app(hash: string) {
  window.location.hash = hash;
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Workbench onSetup={() => {}} live={idleLive()} /></QueryClientProvider>);
}
beforeEach(() => { sessionStorage.clear(); localStorage.clear(); draftStore.reset(); });

it('maps each weight to the phase it shapes in every form', () => {
  expect(phaseOf('summer', 0)).toEqual({ phase: 'early_morning', daytime: true });
  expect(phaseOf('transition', 0)).toEqual({ phase: 'morning', daytime: true });
  expect(phaseOf('transition', 11)).toEqual({ phase: 'early_morning', daytime: false });
  expect(phaseOf('winter', 3)).toEqual({ phase: 'late_afternoon', daytime: false });
  expect(phaseOf('winter', 11)).toEqual({ phase: 'late_morning', daytime: false });
  expect(numbers({ [weightName('summer', 0)]: '120,5', summer_1: 'x' })).toEqual({ summer_0: 120.5 });
  expect(wallClock(1500)).toBe('01:00 am nächsten Tag');
  expect(wallClock(-30)).toBe('23:30 am Vortag');
});

it('says "Noch unbekannt" without a guessed bar when the live value is missing', async () => {
  setup();
  app('#/day-phase');
  expect(await screen.findByText('Noch unbekannt', {}, { timeout: 5000 })).toBeVisible();
  expect(screen.queryByRole('group', { name: 'Phasen des Tages' })).not.toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Verbindung prüfen' })).toBeVisible();
});

it('shows all twelve changes of a chosen day in local time', async () => {
  setup();
  app('#/day-phase/date?date=2027-06-21');
  expect(await screen.findByText(/Sonnenaufgang um 05:16 Uhr/)).toBeVisible();
  expect(screen.getByText('00:10 Uhr bis 01:10 Uhr')).toBeVisible();
  for (const phase of ['Frühmorgen', 'Später Nachmittag', 'Nacht']) expect(screen.getAllByText(phase).length).toBeGreaterThan(0);
  for (const day of ['21. März', '28. März', '31. Oktober', '21. Dezember']) expect(screen.getByRole('button', { name: day })).toBeVisible();
});

it('reaches all 36 weights, previews valid input at once and says why zero is refused at the field', async () => {
  const { bodies } = setup();
  const user = userEvent.setup();
  app('#/day-phase/edit');
  await user.click(await screen.findByRole('button', { name: 'Sommer' }));
  const field = await screen.findByRole('textbox', { name: 'Teile für Frühmorgen' });
  expect(field).toHaveValue('110');
  for (const form of ['Übergang', 'Winter', 'Sommer']) {
    await user.click(screen.getByRole('button', { name: form }));
    expect(screen.getAllByRole('textbox')).toHaveLength(12);
  }
  const input = screen.getByRole('textbox', { name: 'Teile für Frühmorgen' });
  await user.clear(input); await user.type(input, '0');
  expect(await screen.findByText('Diese Phase braucht Zeit – gib eine Zahl größer als null ein.')).toBeVisible();
  expect(input).toHaveAttribute('aria-invalid', 'true');
  expect(screen.getByText(/Die Leiste zeigt den letzten gültigen Stand/)).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Jahr prüfen' }));
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Teile für Frühmorgen' })).toHaveFocus());
  expect(bodies.every(body => body.kind === 'day')).toBe(true);
  await user.clear(input); await user.type(input, '120,5');
  await waitFor(() => expect(bodies.at(-1)).toMatchObject({ kind: 'day', parameters: { summer_0: 120.5 } }));
  expect(String(bodies.at(-1)!.date)).toMatch(/-06-21$/);
  expect(screen.getByText(/Prüfe vor dem Speichern das ganze Jahr/)).toBeVisible();
});

it('checks the year with the unsaved values before saving is offered and keeps them on the way back', async () => {
  const { bodies } = setup();
  const user = userEvent.setup();
  app('#/day-phase/edit');
  await user.click(await screen.findByRole('button', { name: 'Sommer' }));
  const field = await screen.findByRole('textbox', { name: 'Teile für Frühmorgen' });
  await user.clear(field); await user.type(field, '120');
  await user.click(screen.getByRole('button', { name: 'Jahr prüfen' }));
  expect(await screen.findByText('365 Tage im Blick')).toBeVisible();
  expect(screen.getByText(/Alle Phasen dauern mindestens 30 Minuten/)).toBeVisible();
  expect(bodies.find(body => body.kind === 'year')).toMatchObject({ parameters: { summer_0: 120 } });
  expect(screen.getByRole('button', { name: 'Änderung ansehen' })).toBeEnabled();
  expect(screen.getByRole('link', { name: '28. März' })).toHaveAttribute('href', '#/day-phase/date?date=2027-03-28');
  await user.selectOptions(screen.getByRole('combobox', { name: 'Phase' }), 'night');
  expect(screen.getByRole('link', { name: /Spätester Beginn/ })).toHaveTextContent('01:00 Uhr am nächsten Tag');
  await user.click(screen.getByRole('link', { name: 'Zeiten ändern' }));
  await user.click(await screen.findByRole('button', { name: 'Sommer' }));
  expect(await screen.findByRole('textbox', { name: 'Teile für Frühmorgen' })).toHaveValue('120');
});

it('asks before restoring the standard and keeps the values on Abbrechen', async () => {
  setup({ summer_0: 120 });
  const user = userEvent.setup();
  app('#/day-phase/edit');
  await user.click(await screen.findByRole('button', { name: 'Sommer' }));
  expect(await screen.findByRole('textbox', { name: 'Teile für Frühmorgen' })).toHaveValue('120');
  await user.click(screen.getByRole('button', { name: 'Standard wiederherstellen' }));
  await user.click(await screen.findByRole('button', { name: 'Abbrechen' }));
  expect(screen.getByRole('textbox', { name: 'Teile für Frühmorgen' })).toHaveValue('120');
  await user.click(screen.getByRole('button', { name: 'Standard wiederherstellen' }));
  await user.click(await screen.findByRole('button', { name: 'Vorgaben ausprobieren' }));
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Teile für Frühmorgen' })).toHaveValue('110'));
});

const at = (hours: number) => new Date(Math.floor(Date.now() / 60_000) * 60_000 + hours * 3_600_000).toISOString();
const ownPhases = [{ name: 'morning', main: 'morning', date: '2032-01-02', start: at(-5), end: at(-1) }, { name: 'Siesta', main: 'day', date: '2032-01-02', start: at(-1), end: at(1) }, { name: 'night', main: 'night', date: '2032-01-02', start: at(1), end: at(6) }];
function ownSetup(contracts: Record<string, unknown>[], phases: unknown = ownPhases, status = 'valid') {
  const config = sampleConfig({ contracts: contracts as never });
  const fake = installFakeApi({ revisions: [{ revision: 1, checksum: 'synthetic', config, created_at: '2032-04-05T12:00:00Z' }] });
  fake.routes.push({ match: /^day-phase\/plan$/, respond: () => reply(200, { available: false, reason: 'site_missing' }) });
  const field = (value: unknown) => ({ status, quality: 'healthy', value });
  const socket: SocketLike = { onopen: null, onmessage: null, onclose: null, onerror: null, send() {}, close() {} };
  const live = new LiveStore({ createSocket: () => socket });
  return async (hash: string) => {
    window.location.hash = hash;
    render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Workbench onSetup={() => {}} live={live} /></QueryClientProvider>);
    await waitFor(() => expect(socket.onmessage).not.toBeNull());
    act(() => socket.onmessage?.({ data: JSON.stringify({ type: 'snapshot', epoch_id: 'e', registry_revision: 1, publication_seq: 1, contracts: { 'synthetic.own': { contract_id: 'synthetic.own', fields: { phases: field(phases), value: field('Siesta') } } } }) }));
  };
}
const own = { contract_id: 'synthetic.own', display_name: 'Meine Tageszeiten', type_id: 'blueprint.my_day', type_version: 1, enabled: true, parameters: {}, inputs: [] };
const builtIn = { contract_id: 'synthetic.phase', display_name: 'Eingebaut', type_id: 'day.phase', type_version: 2, enabled: true, parameters: {}, inputs: [] };

it('shows the times of a day phase somebody built, with its own names and without the sun', async () => {
  await ownSetup([own])('#/day-phase');
  expect((await screen.findAllByText('Siesta', {}, { timeout: 5000 }))[0]).toBeVisible();
  expect(screen.getByText(/beginnt die Nacht/)).toBeVisible();
  expect(within(screen.getByRole('group', { name: 'Phasen des Tages' })).getAllByRole('button')).toHaveLength(3);
  expect(screen.getByRole('link', { name: 'Alle Phasen' })).toBeVisible();
  // The weights of the built-in rule do not belong to it.
  expect(screen.queryByText('Ganzes Jahr ansehen')).not.toBeInTheDocument();
  expect(screen.getByRole('link', { name: /Zeiten ändern/ })).toHaveAttribute('href', '#/contracts/view/synthetic.own');
});

it('says where the built-in pages have no meaning for an own rule', async () => {
  await ownSetup([own])('#/day-phase/edit');
  expect(await screen.findByText('Diese Seite gehört zur eingebauten Tagesphase', {}, { timeout: 5000 })).toBeVisible();
});

it('lets two day phases stand side by side and starts with the built-in one', async () => {
  await ownSetup([own, builtIn])('#/day-phase');
  await screen.findByText('Der Standort fehlt. Trage ihn in Home Assistant ein, dann berechnet Prisma die Phasen.', {}, { timeout: 5000 });
  window.location.hash = '#/day-phase?contract=synthetic.own';
  expect((await screen.findAllByText('Siesta'))[0]).toBeVisible();
  expect(screen.getByRole('button', { name: 'Meine Tageszeiten' })).toHaveAttribute('aria-pressed', 'true');
});

it('stays unknown instead of guessing when an own rule has no answer', async () => {
  await ownSetup([own], null, 'unknown')('#/day-phase');
  expect(await screen.findByText('Dein Vertrag nennt gerade keine Phasen – prüfe seine Quellen.', {}, { timeout: 5000 })).toBeVisible();
});

it('reads a list without end times and keeps the German clock', () => {
  const days = ownDays([{ name: 'morning', start: '2032-07-01T04:00:00Z' }, { name: 'Pause', start: '2032-07-01T10:00:00Z' }, { name: 'night', start: '2032-07-01T20:00:00Z', end: '2032-07-02T04:00:00Z' }, { start: 'x' }, 7]);
  expect(days).toHaveLength(1);
  expect(days[0]!.phases.map(row => [row.phase, row.main, row.start, row.minutes])).toEqual([
    ['morning', 'morning', '2032-07-01T06:00:00+02:00', 360], ['Pause', 'day', '2032-07-01T12:00:00+02:00', 600], ['night', 'night', '2032-07-01T22:00:00+02:00', 480]]);
  expect(ownDays({})).toEqual([]);
});
