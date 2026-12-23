import { expect, test } from '@playwright/test';
import { openHousehold, household } from './household';
import { viewChecks } from './viewChecks';
import { CROWD_SIZE, SOURCE_COUNT, crowdScenario, crowdViews } from './views/crowd';

/** Part C of #323: about a hundred contracts stay clear and fluid. */
viewChecks(crowdViews);

test.describe('large household', () => {
  test.use({ viewport: { width: 1280, height: 900 }, colorScheme: 'dark', locale: 'de-DE' });

  test('list, search and filter answer without noticeable waiting', async ({ page }) => {
    expect(household().contracts.length + CROWD_SIZE).toBeGreaterThanOrEqual(100);
    await openHousehold(page, crowdScenario);
    const started = Date.now();
    await page.goto('/#/contracts/list/all');
    await expect(page.getByText('Fernseher im Wohnzimmer').first()).toBeVisible();
    const open = Date.now() - started;

    const search = page.getByRole('searchbox').or(page.getByRole('textbox')).first();
    const typing = Date.now();
    await search.pressSequentially('Keller');
    await expect(page.getByRole('status').filter({ hasText: /Treffer/ })).toContainText('Keller');
    const typed = Date.now() - typing;

    await search.fill('');
    // #309: rooms are the standard order; the choice stays after leaving the page.
    await expect(page.getByRole('heading', { name: 'Wintergarten' })).toBeVisible();
    await expect(page.getByRole('heading', { level: 2 }).first()).toHaveText('Du und dein Tag');
    const clearing = Date.now();
    await page.getByRole('button', { name: /^Filter/ }).click();
    await page.getByRole('dialog').getByRole('combobox', { name: 'Liste ordnen' }).selectOption('topics');
    await page.getByRole('dialog').getByRole('button', { name: /ansehen/ }).click();
    await expect(page.getByRole('heading', { name: 'Klima', exact: true })).toBeVisible();
    const grouped = Date.now() - clearing;
    await page.goto('/#/overview');
    await page.goto('/#/contracts/list/all');
    await expect(page.getByRole('heading', { name: 'Klima', exact: true })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Wintergarten' })).toHaveCount(0);

    console.log(`open ${open} ms · type ${typed} ms · group ${grouped} ms`);
    // Generous limits: they catch a list that freezes, not a slow build machine.
    expect(open).toBeLessThan(10_000);
    expect(typed).toBeLessThan(5_000);
    expect(grouped).toBeLessThan(5_000);
  });

  test('a hundred sources stand by room and stay searchable', async ({ page }) => {
    expect(SOURCE_COUNT).toBeGreaterThanOrEqual(100);
    await openHousehold(page, crowdScenario);
    await page.goto('/#/sources/devices');
    const headings = page.getByRole('heading', { level: 2 });
    await expect(page.getByRole('heading', { name: 'Wintergarten' })).toBeVisible();
    // Rooms alphabetically, then what has no room by kind, then the rest of the page.
    const titles = await headings.allTextContents();
    expect(titles.indexOf('Arbeitszimmer')).toBeLessThan(titles.indexOf('Wintergarten'));
    expect(titles.indexOf('Wintergarten')).toBeLessThan(titles.indexOf('Temperatursensoren'));
    expect(titles.at(-1)).toBe('Mehr zu deinen Quellen');
    const search = page.getByRole('searchbox').first();
    const typing = Date.now();
    await search.pressSequentially('Speisekammer');
    await expect(page.getByRole('link', { name: /Fensterkontakt in der Speisekammer/ })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Wintergarten' })).toHaveCount(0);
    expect(Date.now() - typing).toBeLessThan(5_000);
  });
});
