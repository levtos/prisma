import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it } from 'vitest';
import { installFakeApi, reply } from '../../../test/fakeApi';
import { LogLimits } from './LogLimits';

afterEach(cleanup);
const user = userEvent.setup();

function show(days: number | null, rows = 1200) {
  const api = installFakeApi();
  const limits = { publication: { days, suggested: 365 }, command_log: { days: null, suggested: 365 }, deadline: { days: null, suggested: 90 }, diagnostic_event: { days: null, suggested: 90 } };
  api.routes.push({ match: /^history\/storage$/, respond: () => reply(200, { care: { available: true, limits } }) });
  api.routes.push({ match: /limits\/preview$/, method: 'POST', respond: () => reply(200, { rows }) });
  api.routes.push({ match: /limits\/set$/, method: 'POST', respond: () => reply(200, {}) });
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><LogLimits /></MemoryRouter></QueryClientProvider>);
  return api;
}
const sent = (api: ReturnType<typeof installFakeApi>) => api.calls.filter(call => call.path.endsWith('limits/set')).map(call => call.body);

it('keeps everything until a span is chosen, and names what goes', async () => {
  const api = show(null);
  const row = await screen.findByRole('button', { name: /Stände der Antworten/ });
  expect(row).toHaveTextContent('Bleibt immer');
  await user.click(row);
  const dialog = within(await screen.findByRole('dialog')); const save = dialog.getByRole('button', { name: 'Übernehmen' });
  expect(save).toBeDisabled();
  await user.selectOptions(dialog.getByLabelText('Wie lange bleiben deine Werte?'), 'limit');
  expect(dialog.getByLabelText('Löschen nach … Tagen')).toHaveValue(365);
  expect(await dialog.findByText('1.200 ältere Einträge gehen damit für immer verloren.')).toBeVisible();
  expect(save).toBeDisabled();
  await user.click(dialog.getByRole('checkbox'));
  await user.click(save);
  await waitFor(() => expect(sent(api)).toEqual([{ table: 'publication', days: 365, backup_confirmed: true }]));
});

it('asks nothing when the span only grows', async () => {
  const api = show(90);
  await user.click(await screen.findByRole('button', { name: /90 Tage/ }));
  const dialog = within(await screen.findByRole('dialog'));
  await user.selectOptions(dialog.getByLabelText('Wie lange bleiben deine Werte?'), 'keep');
  expect(dialog.queryByRole('checkbox')).toBeNull();
  await user.click(dialog.getByRole('button', { name: 'Übernehmen' }));
  await waitFor(() => expect(sent(api)).toEqual([{ table: 'publication', days: null, backup_confirmed: false }]));
});
