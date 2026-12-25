import { expect, test, type Page } from '@playwright/test';
import { picture, SIZES } from './acceptance';
import { openHousehold } from './household';
import { viewChecks } from './viewChecks';
import { crowdScenario } from './views/crowd';
import { FOREST, ownViews, worlds } from './views/own';

/** Package 3 of #346: everything here is set by the person, at the phone and at the PC. */
viewChecks(ownViews);

type Json = Record<string, unknown>;
const PLACE = 'GPS-PLACE-EXAMPLE';
/** A camera picture of more than 10 MB that notes where it was taken. */
async function photo(page: Page, type = 'image/jpeg'): Promise<Buffer> {
  const plain = Buffer.from(await page.evaluate(async kind => {
    const canvas = document.createElement('canvas'); canvas.width = 2400; canvas.height = 1600; const paint = canvas.getContext('2d')!;
    const sky = paint.createLinearGradient(0, 0, 0, 1600); sky.addColorStop(0, '#5b8def'); sky.addColorStop(1, '#f6c177'); paint.fillStyle = sky; paint.fillRect(0, 0, 2400, 1600);
    paint.fillStyle = '#2f3e64'; paint.beginPath(); paint.arc(1600, 1450, 520, 0, 7); paint.fill(); paint.fillStyle = '#f2cfae'; paint.beginPath(); paint.arc(1600, 760, 330, 0, 7); paint.fill();
    const blob = await new Promise<Blob>(done => canvas.toBlob(value => done(value!), kind, 0.9)); return [...new Uint8Array(await blob.arrayBuffer())];
  }, type));
  if (type !== 'image/jpeg') return plain;
  const note = (marker: number, text: string, length: number) => { const body = Buffer.alloc(length); body.write(text); return Buffer.concat([Buffer.from([0xff, marker, (length + 2) >> 8, (length + 2) & 255]), body]); };
  return Buffer.concat([plain.subarray(0, 2), ...Array.from({ length: 165 }, () => note(0xef, PLACE, 65_000)), plain.subarray(2)]);
}
async function people(page: Page) {
  const written: Json[] = []; const stored: Json[] = [];
  await openHousehold(page, { api: (name, body) => {
    if (name !== 'people/looks') return undefined;
    if (!body) return { items: stored };
    written.push(body); const row = { ...body, version: Number(body.expected_version) + 1 }; stored.splice(0, stored.length, row); return row;
  } });
  await page.goto('/#/settings/people'); await expect(page.getByText('So erkennst du den Zustand')).toBeVisible();
  return written;
}

for (const size of SIZES) test.describe(`own settings ${size.width}px`, () => {
  test.use({ viewport: size, colorScheme: 'dark', locale: 'de-DE' });

  test('a large phone photo becomes a small picture without its place', async ({ page }) => {
    const written = await people(page); const file = await photo(page); expect(file.length).toBeGreaterThan(10_000_000); expect(file.includes(PLACE)).toBe(true);
    // Without a picture the first letter stands in the circle.
    await expect(page.getByRole('img', { name: /Mika/ }).first()).toHaveText('M');
    await page.getByRole('button', { name: 'Bild wählen' }).click(); const dialog = page.getByRole('dialog');
    await dialog.locator('input[type=file]').setInputFiles({ name: 'photo.jpg', mimeType: 'image/jpeg', buffer: file });
    const cut = dialog.getByRole('application', { name: 'Ausschnitt' }); await expect(cut).toBeVisible();
    await cut.scrollIntoViewIfNeeded(); const box = (await cut.boundingBox())!;
    const shown = () => cut.evaluate((node: HTMLCanvasElement) => { const data = node.getContext('2d')!.getImageData(264, 264, 1, 1).data; return [data[0]!, data[1]!, data[2]!]; });
    const before = await shown();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2); await page.mouse.down(); await page.mouse.move(box.x + box.width / 2 - 66, box.y + box.height / 2, { steps: 5 }); await page.mouse.up();
    // The face is right of the middle: after the move it is in the cut.
    expect(await shown()).not.toEqual(before);
    await dialog.getByLabel('Näher heran').fill('1.4'); await picture(page, 'bild-ausschnitt', size.width, 'dark');
    await dialog.getByRole('button', { name: 'Bild übernehmen' }).click(); await page.getByRole('button', { name: 'Übernehmen', exact: true }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Übernommen.' })).toBeVisible(); await picture(page, 'personen-mit-bild', size.width, 'dark');
    const image = String(written[0]!.image); const kept = Buffer.from(image.split(',')[1]!, 'base64');
    expect(image).toMatch(/^data:image\/png;base64,/); expect(kept.length).toBeLessThanOrEqual(200_000); expect(kept.includes(PLACE)).toBe(false);
    expect([kept.readUInt32BE(16), kept.readUInt32BE(20)]).toEqual([256, 256]);
  });

  test('sources keep their place while reports come in', async ({ page }) => {
    test.setTimeout(90_000);
    let round = 0;
    await openHousehold(page, { ...crowdScenario, api: (name, body, url) => {
      const answer = crowdScenario.api!(name, body, url); if (name !== 'sources/current') return answer;
      // Every report changes; some sources fall silent for a while, so their text grows.
      round += 1; return (answer as Json[]).map((row, index) => (index + round) % 3 ? { ...row, value: typeof row.value === 'number' ? row.value + round * 1000.5 : row.value } : { ...row, availability: 'unavailable', value: null });
    } });
    await page.goto('/#/sources/devices'); await expect(page.getByRole('heading', { name: 'Wintergarten' })).toBeVisible(); await page.waitForLoadState('networkidle');
    const places = () => page.evaluate(() => Object.fromEntries([...document.querySelectorAll('main section')].filter(node => node.querySelector('h2') && !node.querySelector('section')).map(node => [node.querySelector('h2')!.textContent, Math.round(node.getBoundingClientRect().left)])));
    const first = await places(); expect(Object.keys(first).length).toBeGreaterThan(15); expect(new Set(Object.values(first)).size).toBe(size.width > 900 ? 2 : 1);
    const lists: string[] = []; const start = round;
    for (let step = 0; step < 24 && round < start + 3; step++) {
      await page.locator('#main').evaluate((node, down) => { node.scrollTop += down; }, step % 2 ? 500 : -300); await page.waitForTimeout(1500);
      const now = await places(); for (const [name, left] of Object.entries(now)) if (name in first && first[name] !== left) lists.push(`${name} moved`);
    }
    expect(round).toBeGreaterThan(start); expect(lists).toEqual([]);
  });

  test('an own colour world applies at once and stays after a reload', async ({ page }) => {
    await openHousehold(page, worlds(FOREST)); await page.goto('/#/settings/appearance');
    await page.getByRole('combobox', { name: 'Farben' }).selectOption('Wald');
    const background = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor); await expect.poll(background).toBe('rgb(14, 26, 18)');
    await page.reload(); await expect.poll(background).toBe('rgb(14, 26, 18)');
    await page.goto('/#/contracts/list/all'); await expect(page.getByText('Fenster in der Küche').first()).toBeVisible(); await picture(page, 'farbwelt-in-benutzung', size.width, 'dark');
  });

  test('old addresses of the tools lead to the new area', async ({ page }) => {
    await openHousehold(page); await page.goto('/#/settings/extensions'); await expect(page).toHaveURL(/#\/tools$/);
  });
});
test('WebP is accepted as well', async ({ page }) => {
  await people(page); await page.getByRole('button', { name: 'Bild wählen' }).click();
  // Firefox may write another type than asked; the name of the type must fit the content.
  const file = await photo(page, 'image/webp'); test.info().annotations.push({ type: 'format', description: file.subarray(8, 12).toString() }); expect(file.subarray(8, 12).toString()).toBe('WEBP');
  await page.getByRole('dialog').locator('input[type=file]').setInputFiles({ name: 'photo.webp', mimeType: 'image/webp', buffer: file });
  await expect(page.getByRole('application', { name: 'Ausschnitt' })).toBeVisible();
});
