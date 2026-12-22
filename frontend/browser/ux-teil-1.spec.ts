import { expect, test } from '@playwright/test';
import { SIZES, noSideways, picture } from './acceptance';
import { openHousehold } from './household';
import { contractViews } from './views/contracts';
import { dayViews } from './views/day';
import { detailViews } from './views/detail';
import { overviewViews } from './views/overview';
import type { View } from './views/view';
import { savingViews } from './views/saving';
import { wakeViews } from './views/wake';

/**
 * The views of UX part 1 (#322) against the approved pictures: every view opens
 * at 360, 768 and 1280 px with an invented household and never scrolls sideways.
 */
test.describe.configure({ mode: 'parallel' });
const views: View[] = [...overviewViews, ...dayViews, ...contractViews, ...detailViews, ...wakeViews, ...savingViews];

for (const mode of ['dark', 'light'] as const) for (const size of SIZES) test.describe(`${mode} ${size.width}px`, () => {
  test.use({ viewport: size, colorScheme: mode, locale: 'de-DE' });
  for (const view of views.filter(item => mode === 'dark' || item.light)) test(view.key, async ({ page }) => {
    await openHousehold(page, view.scenario);
    await page.goto(`/#${view.path}`);
    await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible();
    // Late answers move the page; whoever clicks waits for them, as a person would.
    if (!view.loading) await page.waitForLoadState('networkidle');
    await view.act?.(page);
    await expect(page.getByText(view.sees).first()).toBeVisible({ timeout: 15_000 });
    if (!view.loading) await page.waitForLoadState('networkidle');
    if (!view.loading) await expect(page.getByText('Lädt …')).toHaveCount(0, { timeout: 15_000 });
    // The awaited words must still stand there once everything has loaded.
    await expect(page.getByText('Dieser Bereich konnte nicht angezeigt werden')).toHaveCount(0);
    await expect(page.getByText(view.sees).first()).toBeVisible();
    await noSideways(page, view.key);
    await picture(page, view.key, size.width, mode);
    // The same open state in a narrow Home Assistant frame and in a low window.
    const extra = size.width === 768 ? { width: 560, height: 720 } : size.width === 1280 ? { width: 1280, height: 720 } : null;
    if (extra) { await page.setViewportSize(extra); await noSideways(page, `${view.key} ${extra.width}x${extra.height}`); }
  });
});

/** Whoever uses only the keyboard sees on every main page where they are, and gets everywhere. */
for (const mode of ['dark', 'light'] as const) for (const size of SIZES) test.describe(`keyboard ${mode} ${size.width}px`, () => {
  test.use({ viewport: size, colorScheme: mode, locale: 'de-DE' });
  for (const view of views.filter(item => item.light && !item.act)) test(`${view.key} by keyboard`, async ({ page }) => {
    await openHousehold(page, view.scenario);
    await page.goto(`/#${view.path}`);
    await expect(page.getByText(view.sees).first()).toBeVisible({ timeout: 15_000 });
    await page.waitForLoadState('networkidle');
    const reachable = await page.evaluate(() => { const all = [...document.querySelectorAll<HTMLElement>('a[href],button:not(:disabled),input:not(:disabled),select:not(:disabled),[tabindex="0"]')].filter(item => item.tabIndex >= 0 && item.checkVisibility({ visibilityProperty: true }) && item.getBoundingClientRect().width > 0 && !item.closest('[inert],[aria-hidden=true]')); all.forEach((item, index) => { item.dataset.stop = String(index); }); return all.length; });
    const seen = new Set<string>(); const faults: string[] = [];
    for (let step = 0; step < reachable * 2 + 12 && seen.size < reachable; step++) {
      await page.keyboard.press('Tab');
      const stop = await page.evaluate(() => {
        const item = document.activeElement as HTMLElement | null; if (!item || item === document.body) return null;
        const style = getComputedStyle(item); const box = item.getBoundingClientRect();
        const ring = style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) >= 2 || style.boxShadow !== 'none';
        return { id: item.dataset.stop ?? '', name: (item.getAttribute('aria-label') ?? item.textContent ?? '').trim().slice(0, 40), ring, inside: box.bottom > 0 && box.top < innerHeight && box.right > 0 && box.left < innerWidth };
      });
      if (!stop) continue;
      if (stop.id) seen.add(stop.id);
      if (!stop.ring) faults.push(`no visible focus: ${stop.name}`);
      if (!stop.inside) faults.push(`outside the window: ${stop.name}`);
    }
    expect(faults).toEqual([]);
    expect(await page.evaluate(stops => [...document.querySelectorAll<HTMLElement>('[data-stop]')].filter(item => !stops.includes(item.dataset.stop!)).map(item => item.textContent?.trim().slice(0, 40)), [...seen]), 'never reached').toEqual([]);
  });
});
