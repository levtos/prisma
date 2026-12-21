import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it } from 'vitest';
import { Workbench } from '@/Workbench';
import { draftStore, numbers, phaseOf, wallClock, weightName } from './model';
import { installFakeApi, reply, sampleConfig } from '../../../test/fakeApi';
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

it('shows all twelve changes of the day in local time without a guessed phase when the live value is missing', async () => {
  setup();
  app('#/day-phase');
  expect(await screen.findByText('Noch unbekannt')).toBeVisible();
  expect(await screen.findAllByRole('listitem')).not.toHaveLength(0);
  expect(screen.getByText('Frühmorgen')).toBeVisible();
  expect(screen.getByText(/Sonnenaufgang 05:15/)).toBeVisible();
  await userEvent.click(screen.getByRole('button', { name: 'Warum?' }));
  expect(screen.getByText(/Prisma misst keine Helligkeit/)).toBeVisible();
});

it('reaches all 36 weights, says why zero is refused at the field and keeps the saved values', async () => {
  const { bodies } = setup();
  const user = userEvent.setup();
  app('#/day-phase/edit');
  const first = await screen.findByRole('textbox', { name: /^Frühmorgen · Teile/ });
  expect(first).toHaveValue('110');
  for (const form of ['Sommer', 'Übergang', 'Winter']) {
    await user.click(screen.getByRole('button', { name: form }));
    expect(screen.getAllByRole('textbox')).toHaveLength(12);
  }
  await user.click(screen.getByRole('button', { name: 'Sommer' }));
  const field = await screen.findByRole('textbox', { name: /^Frühmorgen · Teile/ });
  await user.clear(field); await user.type(field, '0');
  expect(await screen.findAllByText('Diese Phase braucht Zeit – gib eine Zahl größer als null ein.')).not.toHaveLength(0);
  expect(field).toHaveAttribute('aria-invalid', 'true');
  expect(screen.getByRole('button', { name: 'Änderungen prüfen' })).toBeEnabled();
  expect(bodies.every(body => body.kind === 'day')).toBe(true);
  await user.clear(field); await user.type(field, '120,5');
  await waitFor(() => expect(field).not.toHaveAttribute('aria-invalid'));
  expect(screen.getByText(/Prüfe vor dem Speichern das ganze Jahr/)).toBeVisible();
});

it('checks the year with the unsaved values, lists every phase and offers the reference days', async () => {
  const { bodies } = setup();
  const user = userEvent.setup();
  app('#/day-phase/edit');
  const field = await screen.findByRole('textbox', { name: /^Frühmorgen · Teile/ });
  await user.clear(field); await user.type(field, '120');
  await user.click(screen.getByRole('link', { name: 'Jahr prüfen' }));
  await user.click(await screen.findByRole('button', { name: 'Jahr prüfen' }));
  expect(await screen.findByText(/365 Tage geprüft/)).toBeVisible();
  expect(screen.getByText(/Alle Phasen dauern mindestens 30 Minuten/)).toBeVisible();
  expect(bodies.at(-1)).toMatchObject({ kind: 'year', parameters: { summer_0: 120 } });
  expect(screen.getAllByRole('row')).toHaveLength(13);
  await user.click(screen.getByRole('button', { name: 'Zeitumstellung 28.03.2027' }));
  expect(await screen.findByText('Alle zwölf Wechsel am 28.03.2027')).toBeVisible();
  await user.click(screen.getByRole('link', { name: 'Zur Stelle' }));
  expect(await screen.findByRole('textbox', { name: /^Frühmorgen · Teile/ })).toHaveValue('120');
});

it('asks before restoring the standard and keeps the values on Abbrechen', async () => {
  setup({ summer_0: 120 });
  const user = userEvent.setup();
  app('#/day-phase/edit');
  expect(await screen.findByRole('textbox', { name: /^Frühmorgen · Teile/ })).toHaveValue('120');
  await user.click(screen.getByRole('button', { name: 'Standard wiederherstellen' }));
  await user.click(await screen.findByRole('button', { name: 'Abbrechen' }));
  expect(screen.getByRole('textbox', { name: /^Frühmorgen · Teile/ })).toHaveValue('120');
  await user.click(screen.getByRole('button', { name: 'Standard wiederherstellen' }));
  const dialog = await screen.findByRole('alertdialog');
  await user.click(Array.from(dialog.querySelectorAll('button')).find(button => button.textContent === 'Standard wiederherstellen')!);
  await waitFor(() => expect(screen.getByRole('textbox', { name: /^Frühmorgen · Teile/ })).toHaveValue('110'));
});
