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
    else if (name === 'registry/adopted') data = { collections: {}, catalogs: {}, versions: [] };
    else if (name === 'registry/active') data = active;
    else if (name === 'registry/active/export') data = config;
    else if (name === 'registry/revisions') data = [active];
    else if (name === 'registry/drafts' || name === 'catalogs' || name === 'sources/current') data = [];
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

/** #322: a row names the question first and carries its answer, so the link name only starts with it. */
const rowOf = (page: Page, name: string) => page.locator('#main').getByRole('link', { name: new RegExp(`^${name}`) }).first();

test('Back restores filters and the main scroll position in Firefox', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  const longName = await syntheticContracts(page, false);
  await page.goto('/#/contracts/list/all');
  const main = page.locator('#main');
  const name = rowOf(page, longName).getByText(longName).first();
  await expect(name).toHaveCSS('white-space', 'normal');
  await expect(name).toHaveCSS('overflow-wrap', 'anywhere');
  const modules = page.getByRole('button', { name: 'Modulleiste umschalten' });
  await expect(modules).toHaveAttribute('aria-expanded', 'true');
  await modules.click();
  await expect(modules).toHaveAttribute('aria-expanded', 'false');
  await modules.click();
  await expect(modules).toHaveAttribute('aria-expanded', 'true');
  await expect(rowOf(page, 'Synthetic entry 030')).toBeAttached();
  const group = page.getByRole('dialog', { name: 'Verträge filtern' }).getByLabel('Gruppe', { exact: true });
  await page.getByRole('button', { name: /^Filter/ }).click();
  await group.selectOption('media');
  await expect(page).toHaveURL(/category=media/);
  await expect(group).toHaveValue('media');
  await page.keyboard.press('Escape');
  await page.getByRole('searchbox').fill('Synthetic entry');
  await expect(page).toHaveURL(/category=media/);
  await expect(page).toHaveURL(/q=Synthetic(?:\+|%20)entry/);
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  const target = rowOf(page, 'Synthetic entry 030');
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
  await expect(page.getByRole('searchbox')).toHaveValue('Synthetic entry');
  await expect.poll(async () => Math.abs(await main.evaluate(element => element.scrollTop) - position)).toBeLessThan(2);
  await page.getByRole('button', { name: /^Filter/ }).click();
  await expect(group).toHaveValue('media');
});

for (const width of [915, 1440]) {
  test(`row contracts fit and support keyboard actions at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const longName = await syntheticContracts(page, true);
    await page.goto('/#/contracts/list/all');
    const main = page.locator('#main');
    const row = rowOf(page, longName);
    await expect(row.getByText('Noch unbekannt', { exact: true })).toBeVisible();

    const available = await page.locator('#route-content').evaluate(element => element.clientWidth);
    if (width === 915) {
      expect(available).toBeGreaterThan(550);
      expect(available).toBeLessThan(880);
    }
    expect(await main.evaluate(element => element.scrollWidth - element.clientWidth)).toBeLessThanOrEqual(1);

    // Name, answer and neighbouring rows never cover each other.
    const boxes = [row.getByText(longName).first(), row.getByText('Noch unbekannt', { exact: true }), rowOf(page, 'Synthetic entry 001')];
    const cells = await Promise.all(boxes.map(box => box.boundingBox()));
    for (const [i, left] of cells.entries()) {
      if (!left) throw new Error('Missing contract cell');
      for (const right of cells.slice(i + 1)) {
        if (!right) throw new Error('Missing contract cell');
        const overlap = Math.min(left.x + left.width, right.x + right.width) - Math.max(left.x, right.x);
        const overlapY = Math.min(left.y + left.height, right.y + right.height) - Math.max(left.y, right.y);
        expect(Math.min(overlap, overlapY)).toBeLessThanOrEqual(1);
      }
    }

    await page.getByRole('searchbox').fill('synthetic.000');
    await expect(row.getByText(/gefunden bei: Kennung/)).toBeVisible();
    await expect(page.getByText('Nur im Entwurf', { exact: true })).toHaveCount(0);
    await row.focus();
    await expect(row).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(/contracts\/view\/synthetic\.000/);
    // The number of sources and the editor moved from the row to "Alle Einzelheiten".
    await page.goto('/#/contracts/view/synthetic.000/details');
    await expect(page.getByText('Noch keine Eingänge verknüpft.')).toBeVisible();
    const edit = page.getByRole('button', { name: 'Genauer einstellen' });
    await edit.focus();
    await page.keyboard.press('Enter');
    await expect(page.getByRole('dialog', { name: 'Vertrag bearbeiten' })).toBeVisible();
    await expect(page.getByText('Nur im Entwurf', { exact: true })).toHaveCount(0);
  });
}
