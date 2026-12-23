import { expect, test } from '@playwright/test';
import { openHousehold, household } from './household';
import { viewChecks } from './viewChecks';
import { CROWD_SIZE, crowdScenario, crowdViews } from './views/crowd';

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
    const clearing = Date.now();
    await page.getByRole('button', { name: /^Filter/ }).click();
    await page.getByRole('dialog').getByRole('checkbox', { name: 'Nach Bereich gruppieren' }).click();
    await page.getByRole('dialog').getByRole('button', { name: /ansehen/ }).click();
    await expect(page.getByRole('heading', { name: 'Wintergarten' })).toBeVisible();
    const grouped = Date.now() - clearing;

    console.log(`open ${open} ms · type ${typed} ms · group ${grouped} ms`);
    // Generous limits: they catch a list that freezes, not a slow build machine.
    expect(open).toBeLessThan(10_000);
    expect(typed).toBeLessThan(5_000);
    expect(grouped).toBeLessThan(5_000);
  });
});
