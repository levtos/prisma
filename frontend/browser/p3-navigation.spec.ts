import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';

async function syntheticContracts(page: Page, rowStorage: boolean) {
  const longName = 'Synthetic entry 000 with a long display name that stays readable in the Home Assistant panel';
  const capabilities = JSON.parse(readFileSync('test/fixtures/capabilities.json', 'utf8'));
  const boolean = { type: 'bool', required: true, physical_state: false };
  const contracts = Array.from({ length: 100 }, (_, index) => ({ contract_id: `synthetic.${String(index).padStart(3, '0')}`, display_name: index === 0 ? longName : `Synthetic entry ${String(index).padStart(3, '0')}`, type_id: 'synthetic.echo', type_version: 1, enabled: true, inputs: [], parameters: {} }));
  const config = { config_schema_version: 1, dependencies: [], sources: [], bindings: [], catalogs: [], contracts, definitions: [{ type_id: 'synthetic.echo', type_version: 1, language_version: 1, inputs: [], schema: { fields: { value: boolean }, available_projection: ['value'] }, outputs: { value: { op: 'literal', value: true, schema: boolean } } }] };
  const active = { revision: 1, checksum: 'synthetic', config, created_at: '2032-04-05T12:00:00Z' };
  await page.route('**/api/v1/**', async route => {
    const name = new URL(route.request().url()).pathname.split('/api/v1/')[1];
    let data: unknown = {};
    if (name === 'setup/status') data = { phase: 'completed', onboarding_complete: true, database_configured: true, installation_id: 'synthetic-installation' };
    else if (name === 'info') data = { version: 'synthetic', object_storage: rowStorage, installation_id: 'synthetic-installation', epoch_id: 'synthetic-epoch', server_time: '2032-04-05T12:00:00Z' };
    else if (name === 'capabilities') data = capabilities;
    else if (name === 'registry/active') data = active;
    else if (name === 'registry/active/export') data = config;
    else if (name === 'registry/revisions') data = [active];
    else if (name === 'registry/drafts' || name === 'catalogs') data = [];
    else if (name?.startsWith('registry/objects/contract/')) data = { row_version: 1, payload: contracts.find(contract => contract.contract_id === decodeURIComponent(name.split('/').at(-1)!)) };
    else if (name === 'editorial') data = { items: contracts.map(contract => ({ object: { kind: 'contract', id: contract.contract_id }, editorial_version: 1, category: 'media', room: { mode: 'none', area_id: null, name: '', icon: 'mdi:home', missing: false } })), draft_items: [] };
    else if (name?.startsWith('history/query/')) data = { items: [], next_cursor: null };
    else if (name === 'diagnostics/problems') data = { problems: [] };
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(data) });
  });
  await page.routeWebSocket('**/api/v1/ws', socket => {
    socket.onMessage(message => {
      const value = JSON.parse(String(message));
      if (value.type === 'hello') socket.send(JSON.stringify({ type: 'welcome', installation_id: 'synthetic-installation' }));
      if (value.type === 'subscribe') socket.send(JSON.stringify({ type: 'snapshot', epoch_id: 'synthetic-epoch', publication_seq: 1, registry_revision: 1, contracts: {} }));
    });
  });
  return longName;
}

test('Back restores filters and the main scroll position in Firefox', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  const longName = await syntheticContracts(page, false);
  await page.goto('/#/contracts/list/all');
  const main = page.locator('#main');
  const name = page.getByRole('link', { name: longName, exact: true });
  await expect(name).toHaveCSS('white-space', 'normal');
  await expect(name).toHaveCSS('overflow-wrap', 'anywhere');
  const collapse = page.getByRole('button', { name: 'Navigation einklappen' });
  await expect(collapse).toBeVisible();
  await collapse.click();
  const expand = page.getByRole('button', { name: 'Navigation ausklappen' });
  await expect(expand).toBeVisible();
  await expand.click();
  await expect(collapse).toBeVisible();
  await expect(page.getByRole('link', { name: 'Synthetic entry 030', exact: true })).toBeAttached();
  await page.getByLabel('Kategorie', { exact: true }).selectOption('media');
  await expect(page).toHaveURL(/category=media/);
  await expect(page.getByLabel('Kategorie', { exact: true })).toHaveValue('media');
  await page.getByLabel('Verträge suchen', { exact: true }).fill('Synthetic entry');
  await expect(page).toHaveURL(/category=media/);
  await expect(page).toHaveURL(/q=Synthetic(?:\+|%20)entry/);
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  const target = page.getByRole('link', { name: 'Synthetic entry 030', exact: true });
  await expect(async () => {
    await target.scrollIntoViewIfNeeded();
    expect(await main.evaluate(element => element.scrollTop)).toBeGreaterThan(100);
  }).toPass();
  const position = await main.evaluate(element => element.scrollTop);
  expect(position).toBeGreaterThan(100);
  await target.click();
  await expect(page).toHaveURL(/contracts\/view\/synthetic\.030/);
  await expect(main.getByRole('heading', { name: 'Synthetic entry 030', exact: true })).toBeVisible();
  await page.goBack();
  await expect(page.getByLabel('Verträge suchen', { exact: true })).toHaveValue('Synthetic entry');
  await expect(page.getByLabel('Kategorie', { exact: true })).toHaveValue('media');
  await expect.poll(async () => Math.abs(await main.evaluate(element => element.scrollTop) - position)).toBeLessThan(2);
});

for (const width of [915, 1440]) {
  test(`row contracts fit and support keyboard actions at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const longName = await syntheticContracts(page, true);
    await page.goto('/#/contracts/list/all');
    const main = page.locator('#main');
    const name = page.getByRole('link', { name: longName, exact: true });
    const row = main.getByRole('row').filter({ has: name });
    await expect(row.getByText('Unbekannt', { exact: true })).toBeVisible();
    await expect(row.getByText('Eingangsquellen: 0')).toBeVisible();

    const available = await page.locator('#route-content').evaluate(element => element.clientWidth);
    if (width === 915) {
      expect(available).toBeGreaterThan(550);
      expect(available).toBeLessThan(620);
      await expect(row).toHaveCSS('display', 'grid');
    } else await expect(row).toHaveCSS('display', 'table-row');
    expect(await main.evaluate(element => element.scrollWidth - element.clientWidth)).toBeLessThanOrEqual(1);

    const cells = await Promise.all((await row.locator('td').all()).map(cell => cell.boundingBox()));
    for (const [i, left] of cells.entries()) {
      if (!left) throw new Error('Missing contract cell');
      for (const right of cells.slice(i + 1)) {
        if (!right) throw new Error('Missing contract cell');
        const overlap = Math.min(left.x + left.width, right.x + right.width) - Math.max(left.x, right.x);
        const overlapY = Math.min(left.y + left.height, right.y + right.height) - Math.max(left.y, right.y);
        expect(Math.min(overlap, overlapY)).toBeLessThanOrEqual(1);
      }
    }

    const search = page.getByRole('textbox', { name: 'Verträge suchen' });
    await search.fill('synthetic.000');
    await expect(row.getByText('Treffer in Kennung')).toBeVisible();
    const menu = row.getByRole('button', { name: `Aktionen für ${longName}` });
    await menu.focus();
    await menu.press('Enter');
    const edit = page.getByRole('menuitem', { name: 'Bearbeiten' });
    await expect(edit).toBeVisible();
    await edit.focus();
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(/contracts\/view\/synthetic\.000/);
    await expect(page.getByRole('dialog')).toBeVisible();
    await expect(page.getByText('Nur im Entwurf', { exact: true })).toHaveCount(0);
  });
}
