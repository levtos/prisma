import { expect, test } from '@playwright/test';
import { openHousehold } from './household';
import { FOREST, worlds } from './views/own';

const chosen = { accent: '#ffbb33', primary: '#6366dd', good: '#22bb99', bad: '#dd3355' };
for (const mode of ['light', 'dark']) test('Poppy One and four own colours ' + mode, async ({ page }) => {
  await page.addInitScript(mode => localStorage.setItem('prisma.appearance.v1', JSON.stringify({ mode, palette: 'poppy', calm: true })), mode);
  await openHousehold(page, worlds({ ...FOREST, light: { ...FOREST.light, ...chosen }, dark: { ...FOREST.dark, ...chosen } }));
  await page.goto('/#/settings/appearance');
  const choice = page.getByRole('combobox', { name: 'Farben' });
  await expect(choice).toBeVisible();
  const roles = () => page.evaluate(() => ['accent', 'primary', 'success', 'error'].map(name => getComputedStyle(document.documentElement).getPropertyValue('--' + name).trim()));
  await expect.poll(roles).toEqual(mode === 'light' ? ['#f59e0b', '#4f46e5', '#14b8a6', '#ef4444'] : ['#fcd34d', '#818cf8', '#2dd4bf', '#f87171']);
  await choice.selectOption('Wald');
  await expect.poll(roles).toEqual(Object.values(chosen));
  await page.goto('/#/settings/appearance/colours/forest');
  await expect(page.getByTestId('preview-' + mode)).toBeVisible();
  for (const width of [1440, 360]) {
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    await page.screenshot({ path: test.info().outputPath(mode + width + '.png'), fullPage: true });
  }
});
