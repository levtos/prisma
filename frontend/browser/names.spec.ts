import { readFileSync, readdirSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { contract, openHousehold } from './household';

/** Every shipped template under its own type ID as name: no page shows that raw name (#323). */
type Definition = { type_id: string; type_version: number };
const found = new Map<string, Definition>();
const visit = (value: unknown) => {
  if (Array.isArray(value)) value.forEach(visit);
  else if (value && typeof value === 'object') {
    const row = value as Record<string, unknown>;
    if (row.type_id && row.schema) { const known = found.get(row.type_id as string); if (!known || (row.type_version as number) > known.type_version) found.set(row.type_id as string, row as unknown as Definition); }
    else Object.values(row).forEach(visit);
  }
};
for (const file of readdirSync('../examples').filter(name => name.includes('templates') && name.endsWith('.json'))) visit(JSON.parse(readFileSync(`../examples/${file}`, 'utf8')));
const shipped = [...found.values()];

test.use({ locale: 'de-DE', viewport: { width: 1280, height: 800 } });
for (const path of ['/overview', '/contracts/list/all', '/contracts/new']) test(`no raw template names on ${path}`, async ({ page }) => {
  await openHousehold(page, { config: config => {
    config.definitions = shipped as never;
    config.contracts = shipped.map((row, index) => contract(`example.n${index}`, row.type_id, row.type_id, row.type_version));
  }, live: contracts => { for (const key of Object.keys(contracts)) delete contracts[key]; } });
  await page.goto(`/#${path}`);
  await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible();
  await page.waitForLoadState('networkidle');
  await expect(page.getByText('Lädt …')).toHaveCount(0);
  const text = await page.locator('body').innerText();
  expect(shipped.length).toBeGreaterThan(30);
  expect(shipped.map(row => row.type_id).filter(id => new RegExp(`(^|[^\\w.])${id.replaceAll('.', '\\.')}(?![\\w.])`).test(text))).toEqual([]);
});
