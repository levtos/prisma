import { expect, test } from '@playwright/test';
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
});
