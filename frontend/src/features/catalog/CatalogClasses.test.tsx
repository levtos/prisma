import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { installFakeApi, reply } from '../../../test/fakeApi';
import { wrap } from '../../../test/harness';
import { CatalogClasses } from './CatalogClasses';

afterEach(() => vi.unstubAllGlobals());

it.each([
  [{ error: 'work_worker_failed', failure_reason: 'MemoryError' }, /Ablegen ist im Hintergrund abgebrochen \(Fehlercode MemoryError\)/],
  [{ error: 'unexpected_stage_error' }, /Der Entwurf konnte nicht abgelegt werden/],
])('keeps the classes move ready for retry after a save error', async (failure, message) => {
  const fake = installFakeApi();
  fake.routes.push({
    match: /^catalogs\/classes\/migration$/,
    respond: () => reply(200, {
      package: { format_version: 3 }, resolutions: {},
      preview: { plan_digest: 'synthetic', unresolved: [] },
    }),
  });
  let attempts = 0;
  fake.routes.push({
    match: /^portable\/stage$/,
    respond: () => ++attempts === 1 ? reply(409, failure) : reply(200, { draft_id: 'synthetic-draft' }),
  });
  wrap(<CatalogClasses revision={4} catalogs={[{
    catalog_id: 'media.homepods', version: 1, classification_schema: { values: ['normal'] },
  }]} />);
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: /^Klassen$/ }));
  const dialog = within(await screen.findByRole('dialog'));
  await user.click(dialog.getByRole('button', { name: 'Umzug prüfen' }));
  const stage = dialog.getByRole('button', { name: 'Als Entwurf ablegen' });
  expect(stage).toBeEnabled();
  await user.click(stage);
  await dialog.findByText(message);
  expect(dialog.getByText(/Deine Eingaben sind weiterhin da/)).toBeInTheDocument();
  expect(dialog.queryByText(/markierten Felder/)).not.toBeInTheDocument();
  expect(stage).toBeEnabled();
  await user.click(stage);
  await dialog.findByRole('link', { name: /Entwurf/ });
  const stageRequests = fake.calls.filter(call => call.path === 'portable/stage');
  expect(stageRequests).toHaveLength(2);
  expect(stageRequests[1]?.body).toEqual(stageRequests[0]?.body);
  expect(fake.calls.filter(call => call.path === 'catalogs/classes/migration')).toHaveLength(1);
});
