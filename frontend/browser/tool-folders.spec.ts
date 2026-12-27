import { expect, test } from '@playwright/test';
import { noSideways } from './acceptance';

const origin = 'http://127.0.0.1:4175';
const topics = ['Klima', 'Zeit und Kalender', 'Licht', 'Schlaf', 'Haus und Geräte', 'Rechnen und Zählen', 'Prüfen und Umstellen', 'Medien'];

test('every shipped file opens from its folder in two clicks', async ({ page }) => {
  await page.goto(`${origin}/#/tools`);
  const targets: string[] = [];
  for (const topic of topics) {
    await page.getByRole('link', { name: new RegExp(`^${topic} `) }).click();
    const files = page.getByRole('heading', { level: 3 }).getByRole('link');
    await expect(files.first()).toBeVisible();
    for (const file of await files.all()) {
      const target = await file.getAttribute('href');
      expect(target).toMatch(/#\/tools\/file\//);
      targets.push(target!);
    }
    if (topic === 'Medien') await expect(files).toHaveText(['Titel von heute']);
    await page.getByRole('main').getByRole('link', { name: 'Werkzeuge', exact: true }).click();
  }
  expect(targets).toHaveLength(58);
  expect(new Set(targets).size).toBe(58);
});

for (const width of [360, 1280, 1920]) {
  test(`folder membership and a real trial in Firefox at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto(`${origin}/#/tools`);
    const main = page.getByRole('main');
    const name = `Prüfordner ${width}`;
    await noSideways(page, 'Werkzeuge');
    await main.getByRole('button', { name: 'Neuer Ordner' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('Ordnername').fill(name);
    await dialog.getByRole('button', { name: 'Speichern' }).click();
    await expect(dialog).toBeHidden();
    await main.getByRole('searchbox').fill('Kubikmeter Luft');
    await expect(main.getByText('Temperatur, Luftfeuchte')).toBeVisible();
    await main.getByRole('button', { name: 'Absolute Feuchte in Ordner legen' }).click();
    await dialog.getByRole('checkbox', { name }).check();
    await dialog.getByRole('button', { name: 'Speichern' }).click();
    await expect(dialog).toBeHidden();
    await main.getByRole('link', { name: 'Ausprobieren', exact: true }).click();
    await main.getByRole('button', { name: 'Absolute Feuchte ausprobieren' }).click();
    await expect(main.getByText('Die Luft enthält 8,64 g/m³ Wasser.')).toBeVisible();
    await noSideways(page, 'Werkzeugprobe');

    await page.goto(`${origin}/#/tools`);
    await main.getByRole('link', { name: new RegExp(`^${name} `) }).click();
    await expect(main.getByRole('link', { name: 'Absolute Feuchte', exact: true })).toBeVisible();
    await noSideways(page, 'Eigener Ordner');
  });
}
