import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it } from 'vitest';
import type { JsonObject } from '@/lib/json';
import { installFakeApi, reply } from '../../../test/fakeApi';
import { DaysPage } from '../contracts/detail/DaysPage';
import type { Detail } from '../contracts/detail/useDetail';
import StoragePage from './StoragePage';

afterEach(cleanup);
const user = userEvent.setup();
const show = (ui: React.ReactNode) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>);

const table = (name: string, table_bytes: number, rows = 1000) => ({ name, rows, table_bytes, index_bytes: 0, row_bytes: Math.round(table_bytes / rows) });
const care = { available: true, progress: null, condense: { enabled: false }, duplicates: { state: 'none' }, copies: { state: 'none' }, full_since: '2025-12-24', older_rows: 0 };
function storage(change: JsonObject = {}) {
  const api = installFakeApi();
  const answer = { database_bytes: 12_300_000_000, tables: [table('contract_state_history', 7e9), table('cc_pre_b38_cc_meta', 4e9), table('publication', 3e8)], care: { ...care, ...change } };
  api.routes.push({ match: /^history\/storage$/, respond: () => reply(200, answer) });
  api.routes.push({ match: /^history\/care\//, method: 'POST', respond: () => reply(200, answer.care) });
  show(<StoragePage />);
  return api;
}
const posts = (api: ReturnType<typeof installFakeApi>) => api.calls.filter(call => call.method === 'POST');
const card = async (title: string) => within((await screen.findByRole('heading', { level: 3, name: title })).parentElement!);

it('shows where the space goes and starts nothing by itself', async () => {
  const api = storage();
  expect(await screen.findByText('12,3 GB')).toBeVisible();
  expect(screen.getByText('Verlauf der Antworten').closest('.ux-row')).toHaveTextContent('7 GB');
  expect(screen.queryByRole('button', { name: 'Aufräumen' })).toBeNull();
  expect(posts(api)).toEqual([]);
  await user.click((await card('Doppelte Zeilen im Verlauf')).getByRole('button', { name: 'Vorschau rechnen' }));
  expect(posts(api).map(call => call.path)).toEqual(['history/care/duplicates/preview']);
});

it('cleans up only after a preview and both confirmations', async () => {
  const api = storage({ duplicates: { state: 'ready', preview: { at: 'now', rows: 3_000_000, remove: 2_600_000, gain_bytes: 5.9e9, needed_bytes: 1.4e9 } } });
  const duplicates = await card('Doppelte Zeilen im Verlauf');
  expect(duplicates.getByText('2.600.000 von 3.000.000 Zeilen sind doppelt. Das bringt etwa 5,9 GB.')).toBeVisible();
  await user.click(duplicates.getByRole('button', { name: 'Aufräumen' }));
  const dialog = within(await screen.findByRole('alertdialog'));
  const confirm = dialog.getByRole('button', { name: 'Jetzt aufräumen' });
  expect(confirm).toBeDisabled();
  await user.click(dialog.getByRole('checkbox', { name: /frische Sicherung/ }));
  expect(confirm).toBeDisabled();
  await user.click(dialog.getByRole('checkbox', { name: /mindestens 1,4 GB frei/ }));
  await user.click(confirm);
  await waitFor(() => expect(posts(api)).toHaveLength(1));
  expect(posts(api)[0]).toMatchObject({ path: 'history/care/duplicates/start', body: { preview_at: 'now', backup_confirmed: true, space_confirmed: true } });
});

it('keeps copies that hold rows of their own, and lets a running clean-up be stopped', async () => {
  const api = storage({ progress: { kind: 'duplicates', percent: 34 }, duplicates: { state: 'running' }, copies: { state: 'ready', preview: { at: 'now', rows: 10, tables: 3, gain_bytes: 4e9, open: { contract_state_history: 2 } } } });
  const copies = await card('Alte Sicherungskopien');
  expect(copies.getByText('2 Zeilen gibt es nur noch in den Kopien. Die Kopien bleiben deshalb.')).toBeVisible();
  expect(copies.queryByRole('button', { name: 'Aufräumen' })).toBeNull();
  const running = await card('Doppelte Zeilen im Verlauf');
  expect(running.getByRole('progressbar')).toHaveValue(34);
  await user.click(running.getByRole('button', { name: 'Abbrechen' }));
  expect(posts(api).map(call => call.path)).toEqual(['history/care/duplicates/stop']);
});

it('turns the yearly condensing on only with a backup', async () => {
  const api = storage({ older_rows: 100_001 });
  const condense = await card('Verlauf nach 365 Tagen kürzen');
  expect(condense.getByText('Vor dem 24.12.2025 gibt es mehr als 100.000 Zeilen.')).toBeVisible();
  await user.click(condense.getByRole('button', { name: 'Einschalten' }));
  const dialog = within(await screen.findByRole('alertdialog'));
  expect(dialog.getByRole('button', { name: 'Einschalten' })).toBeDisabled();
  await user.click(dialog.getByRole('checkbox'));
  await user.click(dialog.getByRole('button', { name: 'Einschalten' }));
  await waitFor(() => expect(posts(api).map(call => call.path)).toEqual(['history/care/condense/on']));
});

it('waits while the history is still being prepared', async () => {
  storage({ available: false });
  expect(await screen.findByText(/Prisma ordnet gerade die früheren Stände/)).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Vorschau rechnen' })).toBeNull();
});

it.each([['history', /den Verlauf nach der Zeit/], ['database', /erreicht den Speicher.*versucht es weiter/]])('names the real reason: %s', async (waiting_for, text) => {
  storage({ available: false, waiting_for });
  expect(await screen.findByText(text)).toBeVisible();
});

it('says that older days are daily values without a reason', async () => {
  const api = installFakeApi();
  const at = (hour: string) => `2025-03-04T${hour}:00:00+00:00`;
  api.routes.push({ match: /^history\/days\?.*by=year/, respond: () => reply(200, { by: 'year', condensed_until: at('23'), items: ['value', 'mode'].map(field => ({ field, period: '2025-01-01' })) }) });
  api.routes.push({ match: /^history\/days\?.*by=month/, respond: () => reply(200, { by: 'month', condensed_until: at('23'), items: [{ field: 'value', period: '2025-03-01', known_s: 9, average: 21.456, minimum: 18, minimum_at: at('03'), maximum: 24, maximum_at: at('14') }] }) });
  api.routes.push({ match: /^history\/days\?.*by=day/, respond: () => reply(200, { by: 'day', condensed_until: at('23'), items: [
    { field: 'value', period: '2025-03-04', known_s: 9, average: 21, minimum: 18, minimum_at: at('03'), maximum: 24, maximum_at: at('14'), gaps: [[at('10'), at('12')]] },
    { field: 'mode', period: '2025-03-04', changes: [{ at: at('07'), status: 'valid', value: 'warm' }, { at: at('09'), status: null, value: null }] },
  ] }) });
  const detail = { id: 'c', asked: { name: 'Bad', typeId: 'custom.x' }, fields: { value: { type: 'number' }, mode: { type: 'text' } }, envelope: null } as unknown as Detail;
  show(<DaysPage detail={detail} />);
  expect(await screen.findByText(/Die Begründung ist nicht mehr gespeichert/)).toBeVisible();
  expect((await screen.findByText('März 2025')).closest('.ux-row')).toHaveTextContent('Schnitt 21,46');
  await user.selectOptions(screen.getByLabelText('Je Zeile'), 'day');
  const row = (await screen.findByText('04.03.2025')).closest('.ux-row')!;
  expect(row).toHaveTextContent('Kleinster 18 (04:00) · Größter 24 (15:00) · 2 Stunden ohne Wert');
  await user.selectOptions(screen.getByLabelText('Wert'), 'mode');
  expect((await screen.findByText('04.03.2025')).closest('.ux-row')).toHaveTextContent(/08:00 Warm · 10:00 Lücke/i);
});
