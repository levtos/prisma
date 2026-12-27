import { expect, test, type FrameLocator, type Page } from '@playwright/test';

/**
 * Prisma directly and inside a frame of the same origin, as Kaleido shows it (#357): no bar on
 * the left, no menu button, dialogs and Back work. Real API with invented data
 * (dev/workbench_demo.py). Screenshots go to test-results/framed/.
 */
const LIVE = 'http://127.0.0.1:4175';
test.use({ baseURL: LIVE, locale: 'de-DE' });

async function bare(view: Page | FrameLocator) {
  // The page counts as open once its own content stands there, not the loading screen.
  await expect(view.getByRole('navigation', { name: 'Bereiche von Prisma' })).toBeVisible({ timeout: 8000 });
  await expect(view.getByText('Lädt …')).toHaveCount(0, { timeout: 8000 });
  await expect(view.getByRole('heading', { level: 1 }).first()).toBeVisible();
  await expect(view.getByRole('navigation', { name: 'Module und System' })).toHaveCount(0);
  await expect(view.getByRole('button', { name: 'Menü' })).toHaveCount(0);
  await expect(view.getByRole('complementary')).toHaveCount(0);
}

for (const width of [360, 768, 1280]) for (const colorScheme of ['light', 'dark'] as const) {
  test(`${width}px ${colorScheme}: directly and in a frame`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.emulateMedia({ colorScheme });
    await page.goto('/#/settings/appearance');
    await bare(page);
    await page.screenshot({ path: `test-results/framed/direct-${width}-${colorScheme}.png` });

    await page.route(`${LIVE}/host-frame.html`, route => route.fulfill({ contentType: 'text/html', body: '<!doctype html><title>host</title><body style="margin:0"><iframe title="Prisma" src="/#/" style="border:0;width:100vw;height:100vh"></iframe>' }));
    await page.goto('/host-frame.html');
    const frame = page.frameLocator('iframe[title="Prisma"]');
    await bare(frame);
    const areas = frame.getByRole('navigation', { name: 'Bereiche von Prisma' });
    const more = areas.getByRole('button', { name: 'Mehr' });
    if (await more.isVisible()) {
      await more.click();
      await expect(frame.getByRole('dialog')).toBeVisible();
      await page.keyboard.press('Escape');
      await expect(frame.getByRole('dialog')).toHaveCount(0);
      await expect(more).toBeFocused();
      await more.click();
      await frame.getByRole('dialog').getByRole('link', { name: 'Einstellungen' }).click();
    } else await areas.getByRole('link', { name: 'Einstellungen' }).click();
    const settings = areas.getByRole('link', { name: 'Einstellungen' });
    await expect(settings).toHaveAttribute('aria-current', 'page');
    await expect(frame.getByRole('heading', { level: 1 }).first()).toBeVisible();
    await page.screenshot({ path: `test-results/framed/framed-${width}-${colorScheme}.png` });
    // The browser's Back button: a hash change in the frame never loads the outer page again.
    await page.evaluate(() => history.back());
    // Back stays inside the frame and returns to the overview.
    await expect(areas.getByRole('link', { name: 'Übersicht' })).toHaveAttribute('aria-current', 'page');
    await expect(page).toHaveURL(`${LIVE}/host-frame.html`);
  });
}
