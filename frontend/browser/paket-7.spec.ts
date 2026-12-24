import { expect, test } from '@playwright/test';
import { noSideways } from './acceptance';
import { openHousehold } from './household';
import { viewChecks } from './viewChecks';
import { assumedScenario, assumedViews } from './views/assumed';

/** Package 7 (#316): every new view with all widths, narrow frame, low window, light theme and keyboard. */
viewChecks(assumedViews);

test.describe('assumed values (#326)', () => {
  test.use({ viewport: { width: 1280, height: 900 }, colorScheme: 'dark', locale: 'de-DE' });

  test('the hint is one card per device and leads to the setting; nothing changes by itself', async ({ page }) => {
    const written: string[] = []; // Several reads are POST; the configuration is written below registry/ only.
    page.on('request', request => { if (request.method() !== 'GET' && request.url().includes('/registry/')) written.push(request.url()); });
    await openHousehold(page, assumedScenario());
    await page.goto('/#/');
    await expect(page.getByText('Fernseher: Der Wert ist nur vermutet')).toHaveCount(1);
    await page.getByRole('link', { name: 'Vermutung erlauben?' }).click();
    const choice = page.getByRole('switch', { name: 'Angenommenen Zustand akzeptieren' });
    await expect(choice).not.toBeChecked();
    // The rest of the device is never taken along silently.
    await expect(page.getByRole('checkbox')).not.toBeChecked();
    await expect(page.getByRole('button', { name: 'Prüfen', exact: true })).toBeDisabled();
    expect(written).toEqual([]);
  });

  for (const path of ['/contracts/view/media.tv', '/contracts/view/media.tv/details', '/', '/sources/devices']) for (const answer of [{}, null, [null]]) test(`${path} stays usable when the list of sources is ${JSON.stringify(answer)}`, async ({ page }) => {
    const errors: string[] = []; page.on('pageerror', error => errors.push(error.message));
    const scenario = assumedScenario();
    await openHousehold(page, scenario);
    await page.route('**/api/v1/sources/current', route => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(answer) }));
    await page.goto(`/#${path}`);
    await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible();
    await page.waitForLoadState('networkidle');
    await expect(page.getByText('Dieser Bereich konnte nicht angezeigt werden')).toHaveCount(0);
    expect(errors).toEqual([]);
  });
});

test.describe('help texts on a phone', () => {
  test.use({ viewport: { width: 360, height: 780 }, locale: 'de-DE' });

  test('every help text opens inside the window and never widens the page', async ({ page }) => {
    await openHousehold(page, assumedScenario());
    await page.goto('/#/contracts/view/media.tv/details');
    await expect(page.getByText('Wert jetzt')).toBeVisible();
    await page.waitForLoadState('networkidle');
    await noSideways(page, 'closed');
    const helps = page.locator('#main').getByLabel('Erklärung', { exact: true });
    expect(await helps.count()).toBeGreaterThan(1);
    for (const help of await helps.all()) {
      await help.focus();
      const box = (await page.locator('[role=tooltip]:not(.sr-only)').boundingBox())!;
      expect(box.x).toBeGreaterThanOrEqual(0); expect(box.x + box.width).toBeLessThanOrEqual(360);
      await noSideways(page, 'open');
    }
  });
});
