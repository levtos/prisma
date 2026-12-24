import { expect, test } from '@playwright/test';
import { SIZES, noSideways, picture } from './acceptance';
import { openHousehold } from './household';
import { viewChecks } from './viewChecks';
import { storageViews } from './views/storage';
import { paceScenario } from './views/tools';

/** Package 9 (#318): every new view with all widths, narrow frame, low window, light theme and keyboard. */
viewChecks(storageViews);

for (const size of SIZES) test(`the pace of a blueprint can be set at ${size.width} px (#332)`, async ({ page }) => {
  await page.setViewportSize(size);
  await openHousehold(page, paceScenario);
  await page.goto('/#/settings/extensions/file/day_part%403/steps');
  await expect(page.getByRole('heading', { name: 'Rechentakt' })).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Mindestabstand' })).toHaveValue('60');
  await expect(page.getByRole('textbox', { name: 'Längste Wartezeit' })).toHaveValue('900');
  await noSideways(page, `pace at ${size.width}`);
  await picture(page, 'rechentakt', size.width, 'dark');
});
