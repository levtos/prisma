import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { installFakeApi, reply } from '../../../test/fakeApi';
import { wrap } from '../../../test/harness';
import valid from '../../../test/fixtures/validate-ok.json';
import { CatalogClasses } from './CatalogClasses';

afterEach(() => vi.unstubAllGlobals());

it('moves legacy classes through one row batch and recovers a lost save response by ID', async () => {
  const fake = installFakeApi();
  fake.routes.push({ match: /^info$/, respond: () => reply(200, { object_storage: true }) });
  fake.routes.push({ match: /^catalogs\/classes\/migration$/, respond: () => reply(200, {
    package: { format_version: 3 }, resolutions: {},
    preview: { preview_id: 'synthetic-plan', unresolved: [] },
  }) });
  fake.routes.push({ match: /^registry\/batch\/preview$/, respond: () => reply(200, {
    preview_id: 'synthetic-preview', diff: valid.diff, catalog_entries: 2, retention_shortening: [],
  }) });
  fake.routes.push({ match: /^registry\/batch\/save$/, respond: () => reply(503, { error: 'persistence_unavailable' }) });
  fake.routes.push({ match: /^work\/jobs\/[a-f0-9-]+\/result$/, respond: () => reply(200, { revision: 5 }) });
  wrap(<CatalogClasses revision={4} catalogs={[{
    catalog_id: 'media.homepods', version: 1, classification_schema: { values: ['normal'] },
  }]} />);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Klassen umziehen' }));
  const move = within(await screen.findByRole('dialog', { name: 'Klassen umziehen' }));
  await user.click(move.getByRole('button', { name: 'Prüfen' }));
  const batch = within(await screen.findByRole('dialog', { name: 'Änderungen prüfen' }));
  expect(await batch.findByRole('heading', { name: 'Was ändert sich?' })).toBeVisible();
  const save = batch.getByRole('button', { name: 'Speichern' });
  await user.click(save);
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

  expect(fake.calls.filter(call => call.path === 'catalogs/classes/migration').map(call => call.body))
    .toEqual([{ expected_active_revision: 4 }]);
  expect(fake.calls.filter(call => call.path === 'registry/batch/preview').map(call => call.body))
    .toEqual([{ expected_active_revision: 4, portable: { preview_id: 'synthetic-plan' } }]);
  const saves = fake.calls.filter(call => call.path === 'registry/batch/save').map(call => call.body);
  expect(saves).toHaveLength(1);
  expect(saves[0]).toMatchObject({ preview_id: 'synthetic-preview', request_id: expect.any(String) });
  const { request_id } = saves[0] as { request_id: string };
  expect(fake.calls.some(call => call.method === 'GET' && call.path === `work/jobs/${request_id}/result`)).toBe(true);
  expect(fake.calls.some(call => call.path === 'portable/stage')).toBe(false);
});
