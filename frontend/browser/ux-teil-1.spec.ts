import { expect, test } from '@playwright/test';
import { SIZES, noSideways, picture } from './acceptance';
import { openHousehold } from './household';
import { contractViews } from './views/contracts';
import { dayViews } from './views/day';
import { overviewViews } from './views/overview';
import type { View } from './views/view';

/**
 * The views of UX part 1 (#322) against the approved pictures: every view opens
 * at 360, 768 and 1280 px with an invented household and never scrolls sideways.
 */
const views: View[] = [...overviewViews, ...dayViews, ...contractViews];

for (const mode of ['dark', 'light'] as const) for (const size of SIZES) test.describe(`${mode} ${size.width}px`, () => {
  test.use({ viewport: size, colorScheme: mode });
  for (const view of views.filter(item => mode === 'dark' || item.light)) test(view.key, async ({ page }) => {
    await openHousehold(page, view.scenario);
    await page.goto(`/#${view.path}`);
    await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible();
    await view.act?.(page);
    await expect(page.getByText(view.sees).first()).toBeVisible({ timeout: 15_000 });
    await page.waitForLoadState('networkidle');
    if (!view.loading) await expect(page.getByText('Lädt …')).toHaveCount(0, { timeout: 15_000 });
    // The awaited words must still stand there once everything has loaded.
    await expect(page.getByText('Dieser Bereich konnte nicht angezeigt werden')).toHaveCount(0);
    await expect(page.getByText(view.sees).first()).toBeVisible();
    await noSideways(page, view.key);
    await picture(page, view.key, size.width, mode);
  });
});
