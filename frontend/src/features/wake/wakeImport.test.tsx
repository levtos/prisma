import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it } from 'vitest';
import { Workbench } from '@/Workbench';
import { asArray } from '@/features/authoring/model';
import type { JsonObject } from '@/lib/json';
import { sleepRegistry } from '../../../test/b14-fixtures';
import { installFakeApi } from '../../../test/fakeApi';
import { idleLive } from '../../../test/harness';
import { readSignals } from './model';

const signals = [
  { contract_id: 'synthetic.shower', type_id: 'climate.shower_active', type_version: 1, display_name: 'Dusche', enabled: true, inputs: [], parameters: {} },
  { contract_id: 'synthetic.door', type_id: 'opening.door', type_version: 1, display_name: 'Beispieltür', enabled: true, inputs: [], parameters: {} },
];
const config = { ...sleepRegistry, contracts: [...asArray(sleepRegistry.contracts), ...signals] } as JsonObject;
const file = (change: JsonObject = {}) => JSON.stringify({ format: 'prisma.sleep.sources.v1', hot_water: 'synthetic.shower', floor_door: 'synthetic.door', ...change });

afterEach(() => { window.location.hash = ''; });
async function openImport() {
  const api = installFakeApi({ revisions: [{ revision: 1, created_at: '2030-01-01T00:00:00Z', checksum: 'synthetic', config }] });
  window.location.hash = '#/contracts/view/synthetic.b14.internal?tab=config';
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Workbench onSetup={() => {}} live={idleLive()} /></QueryClientProvider>);
  await userEvent.click(await screen.findByRole('button', { name: 'Wecksignale importieren' }, { timeout: 5000 }));
  const dialog = await screen.findByRole('dialog', { name: 'Wecksignale importieren' });
  return { api, dialog, input: dialog.querySelector<HTMLInputElement>('input[type="file"]')! };
}

it('offers the wake signal import as a Prisma button with an explanation, not as a bare file field', async () => {
  const { dialog, input } = await openImport();
  expect(within(dialog).getByText('Wähle die Datei für deine Dusche und deine Tür.')).toBeVisible();
  expect(within(dialog).getByRole('button', { name: 'Datei wählen' })).toBeVisible();
  expect(input).toHaveAttribute('aria-hidden', 'true');
  expect(input).toHaveClass('sr-only');
  expect(screen.queryByText(/Keine ausgewählt/)).not.toBeInTheDocument();
});

it('refuses a file that is too large with one sentence and changes nothing', async () => {
  const { api, input } = await openImport();
  // Valid apart from its size, so only the size can be the reason.
  await userEvent.upload(input, new File([file() + ' '.repeat(5000)], 'signals.json', { type: 'application/json' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Diese Zuordnung passt nicht – wähle die Datei für deine Wecksignale.');
  expect(window.location.hash).toBe('#/contracts/view/synthetic.b14.internal?tab=config');
  expect(api.calls.filter(call => call.method !== 'GET')).toEqual([]);
});

it('shows the links of a matching file before anything is saved', async () => {
  const { api, input } = await openImport();
  await userEvent.upload(input, new File([file()], 'signals.json', { type: 'application/json' }));
  expect(await screen.findByRole('heading', { level: 1, name: 'Wecksignale verbinden' })).toBeVisible();
  await waitFor(() => expect(screen.getByDisplayValue('Dusche')).toBeVisible());
  expect(screen.getByDisplayValue('Beispieltür')).toBeVisible();
  expect(api.calls.filter(call => call.method !== 'GET')).toEqual([]);
});

it('accepts only the known format and contracts that exist, are switched on and fit', () => {
  expect(readSignals(file(), config as never)).toEqual({ hot_water: 'synthetic.shower', floor_door: 'synthetic.door' });
  for (const text of ['no json', file({ format: 'other' }), file({ hot_water: 'missing' }), file({ hot_water: 'synthetic.door' }), file({ floor_door: 3 })]) expect(readSignals(text, config as never)).toBeNull();
  const off = { ...config, contracts: asArray(config.contracts).map(row => (row as JsonObject).contract_id === 'synthetic.door' ? { ...(row as JsonObject), enabled: false } : row) };
  expect(readSignals(file(), off as never)).toBeNull();
});
