import { expect, test } from '@playwright/test';
import { noSideways } from './acceptance';

/** Package 8 (#330): the narrow device lookup key under „Zugänge“, against the real API (in-memory store). */
const LIVE = 'http://127.0.0.1:4175';
test.use({ baseURL: LIVE, locale: 'de-DE' });

for (const width of [360, 768, 1280]) {
  test(`the device lookup key is explained and fits at ${width} px`, async ({ page }, info) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/#/settings/keys/all');
    const entry = page.getByRole('listitem').filter({ hasText: 'Geräte-Auskunft' });
    await expect(entry).toBeVisible();
    await expect(entry).toContainText('Darf nur fragen, welches Gerät zu einer Lampe oder einem Rollo gehört. Sonst nichts.');
    const renew = entry.getByRole('button', { name: /Zugangsschlüssel erneuern/ });
    await expect(renew).toBeInViewport();
    await noSideways(page, `keys at ${width}`);
    await info.attach(`keys-${width}`, { body: await entry.screenshot(), contentType: 'image/png' });
    await page.screenshot({ path: info.outputPath(`keys-${width}.png`), fullPage: true });
    // Opening the question changes nothing and keeps the page narrow.
    await renew.click();
    await expect(page.getByRole('alertdialog')).toContainText('Geräte-Auskunft');
    await noSideways(page, `question at ${width}`);
  });
}
