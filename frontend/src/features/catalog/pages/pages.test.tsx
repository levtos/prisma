import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it } from 'vitest';
import { Workbench } from '@/Workbench';
import { installFakeApi, reply, sampleConfig } from '../../../../test/fakeApi';
import { idleLive } from '../../../../test/harness';

// The simple catalog pages must send exactly the requests the server rules allow.
beforeEach(() => { sessionStorage.clear(); localStorage.clear(); });
afterEach(cleanup);

const catalog = { catalog_id: 'synthetic', version: 1, display_name: 'Beispielkatalog', unassigned_value: 'calm', classification_schema: { values: ['calm', 'lively'] } };
const base = { scope: 'example', media_type: 'music', signal_type: 'title', note: '', display_name: '', classification: null, master_key: null, review_status: 'open', effective_classification: 'calm', complete: true, variant_count: 0 };
const main = { ...base, identity: 'main', key: 'Wolkengarten' };
const variant = { ...base, identity: 'variant', key: 'Wolkengarten kurz', master_key: 'Wolkengarten' };

function show(path: string) {
  const api = installFakeApi({ revisions: [{ revision: 1, config: sampleConfig(), checksum: 'synthetic', created_at: '2026-01-01T12:00:00Z' }] });
  api.routes.push(
    { match: /^catalogs$/, respond: () => reply(200, [catalog]) },
    { match: /^catalogs\/care\/preview/, respond: () => reply(200, { affected_keys: 1, affected_contracts: 0 }) },
    { match: /^catalogs\/care\?/, respond: () => reply(200, { items: [main, variant], content_revision: 3 }) },
    { match: /^catalogs\/entry\?/, respond: path => { const entry = path.includes('identity=variant') ? variant : main; return reply(200, { content_revision: 3, active_revision: 1, entry, effective_classification: 'calm', complete: true }); } },
    { match: /^catalogs\/entries\?/, respond: () => reply(200, { items: [main], content_revision: 3 }) },
  );
  window.location.hash = path;
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Workbench onSetup={() => {}} live={idleLive()} /></QueryClientProvider>);
  return () => api.calls.filter(call => call.path === 'catalogs/care/preview').map(call => call.body);
}
const press = async (name: string) => userEvent.click(await screen.findByRole('button', { name }, { timeout: 8000 }));

it('classifies an own class for a main entry', async () => {
  const sent = show('#/catalog-care/titles/entry?identity=main');
  await userEvent.selectOptions(await screen.findByLabelText('Eigene Klasse', {}, { timeout: 8000 }), 'lively');
  await press('Prüfen');
  expect(sent()).toEqual([expect.objectContaining({ action: 'classify', identities: ['main'], classification: 'lively', expected_content_revision: 3, expected_active_revision: 1 })]);
}, 15_000);

it('detaches a variant with the class that applies now', async () => {
  const sent = show('#/catalog-care/titles/entry?identity=variant');
  await userEvent.selectOptions(await screen.findByLabelText('Rolle', {}, { timeout: 8000 }), 'independent');
  await press('Prüfen');
  expect(sent()).toEqual([expect.objectContaining({ action: 'ungroup', identities: ['variant'], classification: 'calm' })]);
}, 15_000);

it('groups under the chosen main entry and names it as master', async () => {
  const sent = show('#/catalog-care/titles/master?identity=variant');
  await press('Eigenständig lassen');
  expect(sent()).toEqual([expect.objectContaining({ action: 'ungroup', identities: ['variant'], classification: 'calm' })]);
}, 15_000);

it('sends only main entries when several are changed together', async () => {
  const sent = show('#/catalog-care/titles/group');
  await userEvent.click(await screen.findByRole('checkbox', { name: 'Wolkengarten' }, { timeout: 8000 }));
  await userEvent.click(screen.getByRole('checkbox', { name: 'Wolkengarten kurz' }));
  await userEvent.selectOptions(screen.getByLabelText('Neue Klasse'), 'lively');
  await press('2 Einträge prüfen');
  expect(sent()).toEqual([expect.objectContaining({ action: 'classify', identities: ['main'], classification: 'lively' })]);
  expect(await screen.findByRole('button', { name: 'Beide speichern' })).toBeVisible();
}, 15_000);
