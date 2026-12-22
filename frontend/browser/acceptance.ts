import { mkdirSync } from 'node:fs';
import { expect, type Page } from '@playwright/test';

/** One picture per width, only when UX_SHOTS names a folder; the checks always run. */
export const SIZES = [{ width: 1280, height: 800 }, { width: 768, height: 1024 }, { width: 360, height: 780 }] as const;
const target = process.env.UX_SHOTS;
export async function noSideways(page: Page, label: string) {
  // After a new window size the tabs need a moment to move under "Mehr"; what counts is where the page comes to rest.
  await expect.poll(async () => Math.max(...await page.evaluate(() => [document.documentElement, document.getElementById('main'), ...document.querySelectorAll('[role=dialog], [role=alertdialog]')].map(node => node ? node.scrollWidth - node.clientWidth : 0))), { message: `${label} scrolls sideways`, timeout: 3000 }).toBeLessThanOrEqual(1);
}
export async function picture(page: Page, key: string, width: number, mode: string) {
  if (!target) return;
  mkdirSync(target, { recursive: true });
  // The page scrolls inside #main: show all of it, as in the approved pictures.
  const height = await page.evaluate(() => { const main = document.getElementById('main'); return main ? main.scrollHeight + main.getBoundingClientRect().top : document.documentElement.scrollHeight; });
  const dialog = await page.locator('[role=dialog], [role=alertdialog]').count();
  const original = page.viewportSize()!;
  if (!dialog) await page.setViewportSize({ width, height: Math.min(2600, Math.max(original.height, Math.ceil(height))) });
  await page.screenshot({ path: `${target}/${key}${mode === 'light' ? '-hell' : ''}-${width}.png`, animations: 'disabled' });
  await page.setViewportSize(original);
}
