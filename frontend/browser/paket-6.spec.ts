import { expect, test, type Page } from '@playwright/test';
import { openHousehold } from './household';
import { viewChecks } from './viewChecks';
import { decideViews } from './views/decide';
import { toolViews } from './views/tools';
import { accessViews } from './views/access';
import { restartViews } from './views/restart';

/** The approved pictures of package 6: widths, narrow frame, low window, light theme and keyboard. */
viewChecks([...decideViews, ...toolViews, ...accessViews, ...restartViews]);

/**
 * Behaviour of package 6 (#309) that a picture cannot show. Persons belong to the
 * household; a browser's earlier choice is offered once and never taken silently.
 */
type Json = Record<string, unknown>;
const EARLIER = { mika: { figure: 2, colour: 1 } };

async function people(page: Page, stored: Json[]) {
  const written: Json[] = [];
  await openHousehold(page, {
    api: (name, body) => {
      if (name !== 'people/looks') return undefined;
      if (!body) return { items: stored };
      written.push(body);
      const row = { ...body, version: Number(body.expected_version) + 1 };
      stored.splice(0, stored.length, ...stored.filter(item => item.id !== body.id), row);
      return row;
    },
  });
  await page.addInitScript(earlier => { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.setItem('prisma.people.v1', earlier); } }, JSON.stringify(EARLIER));
  await page.goto('/#/settings/people');
  return written;
}

test.describe('persons of the household', () => {
  test.use({ viewport: { width: 1280, height: 900 }, colorScheme: 'dark', locale: 'de-DE' });

  test('an earlier choice of this browser is taken over only on request', async ({ page }) => {
    const written = await people(page, []);
    const offer = page.getByRole('heading', { name: 'Dieser Browser hat eigene Angaben' });
    await expect(offer).toBeVisible();
    // Until you decide, this browser looks as before and nothing is written.
    await expect(page.getByLabel('Farbe am Rand')).toHaveValue('1');
    expect(written).toEqual([]);
    await page.getByRole('button', { name: 'Für alle Geräte übernehmen' }).click();
    await expect(offer).toHaveCount(0);
    // The drawn figures are gone (#346); only what is still shown is taken over.
    expect(written).toEqual([{ id: 'mika', expected_version: 0, colour: 1 }]);
    await page.reload();
    await expect(page.getByLabel('Farbe am Rand')).toHaveValue('1');
    await expect(offer).toHaveCount(0);
  });

  test('what another device stored is never replaced without a tick', async ({ page }) => {
    const written = await people(page, [{ id: 'mika', version: 3, colour: 2 }]);
    await expect(page.getByLabel('Farbe am Rand')).toHaveValue('2');
    const takeOver = page.getByRole('button', { name: 'Für alle Geräte übernehmen' });
    await expect(takeOver).toBeDisabled();
    await page.getByRole('button', { name: 'Nicht übernehmen' }).click();
    await expect(takeOver).toHaveCount(0);
    expect(written).toEqual([]);
    await page.getByLabel('Farbe am Rand').selectOption('0');
    await page.getByRole('button', { name: 'Übernehmen', exact: true }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Übernommen.' })).toBeVisible();
    expect(written).toEqual([{ id: 'mika', expected_version: 3, colour: 0 }]);
  });
});

/** The real server answers with its content security policy: a data picture must still load. */
test.describe('against the demo server', () => {
  test.use({ baseURL: 'http://127.0.0.1:4175', locale: 'de-DE' });

  test('a person picture is stored and may be shown; a drawing with a script is refused', async ({ page }) => {
    await page.goto('/#/overview');
    const result = await page.evaluate(async () => {
      const svg = (body: string) => `data:image/svg+xml;base64,${btoa(`<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8">${body}</svg>`)}`;
      const put = async (image: string, expected_version: number) => (await fetch('./api/v1/people/looks', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: 'demo', expected_version, image }) })).json();
      const before = await (await fetch('./api/v1/people/looks')).json() as { items: { id: string; version: number }[] };
      const version = before.items.find(item => item.id === 'demo')?.version ?? 0;
      const refused = await put(svg('<script>1</script>'), version);
      const stored = await put(svg('<circle cx="4" cy="4" r="4"/>'), version);
      const shown = await new Promise<number>(done => { const image = new Image(); image.onload = () => done(image.naturalWidth); image.onerror = () => done(0); image.src = stored.image; document.body.append(image); });
      return { refused: refused.error, shown };
    });
    expect(result).toEqual({ refused: 'person_image_unsafe', shown: 8 });
  });
});
