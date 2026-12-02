import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { useActiveRevision } from '@/lib/queries';
import { t } from '@/i18n';
import { Workbench } from '@/Workbench';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { idleLive } from '../../../test/harness';
import { installFakeApi, reply } from '../../../test/fakeApi';
import { wrap } from '../../../test/harness';
import { CatalogCleanup } from './CatalogCleanup';
import { CatalogScopeRepair } from './CatalogScopeRepair';

const catalog = { catalog_id: 'synthetic.catalog', version: 1, classification_schema: { values: [] } };
const created_at = '2032-04-05T12:00:00Z';

function ScopeRepair() {
  const active = useActiveRevision();
  return active.data && <CatalogScopeRepair activeRevision={active.data.revision} />;
}

it('explains a newer revision and only saves a newly checked scope plan', async () => {
  const fake = installFakeApi({ revisions: [{ revision: 13, checksum: 'a', config: {}, created_at }] });
  const result = {
    plan_digest: 'fresh-plan', clear_pc: true, affected_contracts: ['synthetic.contract'],
    catalogs: [{ catalog_id: catalog.catalog_id, definition_version: 1, moved: 2, collisions: 0, removed: 1, conflicts: 3 }],
  };
  fake.routes.push({ match: /^catalogs\/scope\/preview$/, respond: (_path, body) => {
    if (body.expected_active_revision === 13) {
      fake.revisions.push({ revision: 15, checksum: 'b', config: {}, created_at });
      return reply(409, { error: 'active_revision_conflict', details: { expected_revision: 13, current_revision: 15 } });
    }
    return reply(200, { ...result, complete: false });
  } });
  fake.routes.push({ match: /^catalogs\/scope\/apply$/, respond: () => reply(200, { ...result, complete: true }) });
  wrap(<ScopeRepair />);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: t('b21.repair.title') }));
  const dialog = within(await screen.findByRole('dialog'));
  expect(await dialog.findByText(/von 13 auf 15/)).toBeVisible();
  expect(dialog.queryByRole('button', { name: 'Speichern' })).not.toBeInTheDocument();
  await waitFor(() => expect(fake.calls.filter(call => call.path === 'registry/active').length).toBeGreaterThan(1));
  await user.click(dialog.getByRole('button', { name: 'Erneut prüfen' }));
  expect(await dialog.findByText('Verschoben: 2 · Entfernt: 1 · Strittig: 3')).toBeVisible();
  expect(dialog.getByRole('link', { name: 'synthetic.contract' })).toHaveAttribute('href', '/contracts/view/synthetic.contract');
  await user.click(dialog.getByRole('button', { name: 'Speichern' }));
  expect(await dialog.findByText(t('b21.repair.done'))).toBeVisible();
  expect(fake.calls.filter(call => call.path === 'catalogs/scope/apply').map(call => call.body)).toEqual([
    expect.objectContaining({ expected_active_revision: 15, plan_digest: 'fresh-plan', confirmed: true }),
  ]);
});

it('invalidates cleanup confirmation when only a filter changes', async () => {
  const fake = installFakeApi();
  let inspections = 0;
  fake.routes.push({ match: /^catalogs\/cleanup\/preview$/, respond: () => reply(200, {
    plan_id: 'synthetic-plan', plan_digest: String(++inspections), counts: {}, items: [],
    total: 1, filtered: 1, selected: [], reset_counters: true, next_offset: null,
    counters_before: 1, catalog_count: 1, sources: [],
  }) });
  fake.routes.push({ match: /^catalogs\/cleanup\/apply$/, respond: () => reply(200, { removed: 0, reset_counters: true }) });
  wrap(<CatalogCleanup catalog={catalog} />);
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: t('b20.cleanup.title') }));
  const dialog = within(await screen.findByRole('dialog'));
  const confirmation = await dialog.findByRole('checkbox', { name: t('b20.cleanup.confirm', { n: 0 }) });
  await user.click(confirmation);
  await user.selectOptions(dialog.getByLabelText(t('b20.cleanup.kind')), 'unclear');
  expect(dialog.getByText(t('b39.preview.outdated'))).toBeVisible();
  expect(confirmation).toBeDisabled();
  expect(dialog.queryByRole('button', { name: 'Aufräumen' })).not.toBeInTheDocument();
  await user.click(dialog.getByRole('button', { name: 'Prüfen' }));
  await waitFor(() => expect(confirmation).toBeEnabled());
  expect(confirmation).not.toBeChecked();
  await user.click(confirmation);
  await user.click(dialog.getByRole('button', { name: 'Aufräumen' }));
  expect(await dialog.findByText(t('b20.cleanup.done', { n: 0 }))).toBeVisible();
  expect(fake.calls.filter(call => call.path === 'catalogs/cleanup/apply').map(call => call.body))
    .toEqual([expect.objectContaining({ plan_digest: '2', confirmed: true })]);
});

it('keeps the catalog view between pages and shows the selected rows behind the primary action', async () => {
  const fake = installFakeApi({ revisions: [{ revision: 4, checksum: 'synthetic', config: {}, created_at }] });
  fake.routes.push({ match: /^info$/, respond: () => reply(200, { object_storage: true }) });
  fake.routes.push({ match: /^catalogs$/, respond: () => reply(200, [catalog]) });
  fake.routes.push({ match: /^catalogs\/care\?/, respond: () => reply(200, {
    items: [{ identity: 'synthetic-a', key: 'Synthetic Paper Planet', display_name: 'Synthetic Paper Planet', catalog_id: catalog.catalog_id,
      definition_version: catalog.version, scope: 'default', media_type: 'music', signal_type: 'title', classification: 'example',
      master_key: null, note: '', complete: true, effective_classification: 'example', semantic_digest: 'synthetic' }],
    content_revision: 1, next_cursor: null,
  }) });
  window.location.hash = '#/catalog-care';
  sessionStorage.removeItem('wuschel.catalogCareView');
  try {
    render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <Workbench onSetup={() => {}} live={idleLive()} />
    </QueryClientProvider>);
    const user = userEvent.setup();
    const reviewed = await screen.findByRole('button', { name: 'Geprüft' });
    await user.click(reviewed);
    expect(reviewed).toHaveAttribute('aria-pressed', 'true');
    await user.click(await screen.findByRole('checkbox', { name: 'Titel auswählen: Synthetic Paper Planet' }));
    await user.click(screen.getByRole('button', { name: 'Bearbeiten (1)' }));
    expect(screen.getByRole('heading', { name: /1 ausgewählt/ })).toBeVisible();
    expect(screen.getByRole('button', { name: 'Klasse setzen' })).toBeVisible();
    const navigation = within(screen.getByRole('navigation', { name: 'Hauptnavigation' }));
    await user.click(navigation.getByRole('link', { name: 'Klassen' }));
    expect(await screen.findByRole('heading', { name: 'Klassen', level: 1 })).toBeVisible();
    await user.click(navigation.getByRole('link', { name: 'Titel abgleichen' }));
    expect(await screen.findByRole('heading', { name: 'Titel abgleichen', level: 1 })).toBeVisible();
    await user.click(navigation.getByRole('link', { name: t('b22.nav.allCatalogs') }));
    expect(await screen.findByRole('button', { name: 'Geprüft' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Bearbeiten (0)' })).toBeDisabled();
  } finally {
    sessionStorage.removeItem('wuschel.catalogCareView');
  }
});
