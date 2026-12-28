import { expect, type Page } from '@playwright/test';
import { noSideways } from './acceptance';

const SERIES = 'Über den Wolkenrand';
const FILM = 'Das Kupferufer';
const SONG = 'Fenster aus Goldstaub';
const VERSIONS = ['Remix', 'Live', 'Nachtmix'].map(name => `${SONG} (${name})`);
const library = (app: string, q: string, art = '') => `/#/mediathek?${new URLSearchParams({ app, q, art })}`;
const appId = (width: number) => `example.film.${width}`;
const musicId = (width: number) => `example.music.${width}`;
const dialog = (page: Page) => page.getByRole('dialog', { name: 'Was ändert sich?' });

async function checked(page: Page) {
  const button = page.getByRole('button', { name: 'Änderungen prüfen', exact: true });
  await expect(button).toBeEnabled();
  await button.press('Enter');
  await expect(dialog(page)).toBeVisible();
  await noSideways(page, 'Mediathek-Vorschau');
  return dialog(page);
}
async function save(page: Page) {
  await dialog(page).getByRole('button', { name: 'Jetzt speichern', exact: true }).click();
  await expect(dialog(page)).toHaveCount(0, { timeout: 15_000 });
  await expect(page.getByText('Änderungen gespeichert.', { exact: true })).toBeVisible();
}
async function title(page: Page, name: string) {
  await page.getByRole('link', { name, exact: true }).click();
  await expect(page.getByRole('heading', { name, exact: true, level: 1 })).toBeVisible();
  await noSideways(page, name);
}
async function expandSeries(page: Page) {
  const button = page.getByRole('button', { name: `${SERIES} auf- oder zuklappen`, exact: true });
  await expect(button).toBeVisible();
  if (await button.getAttribute('aria-expanded') === 'false') {
    await button.focus();
    await page.keyboard.press('Enter');
  }
}
async function season(page: Page, number: number) {
  const button = page.getByRole('button', { name: new RegExp(`^Staffel ${number} · `) });
  await expect(button).toBeVisible();
  if (await button.getAttribute('aria-expanded') === 'false') await button.click();
}
async function family(page: Page, app: string, name: string) {
  const query = new URLSearchParams({
    catalog_id: 'media.appletv_titles', definition_version: '1', app, q: name, signal_type: 'title', grouped: 'false',
  });
  const reply = await page.request.get(`/api/v1/catalogs/care?${query}`);
  expect(reply.ok()).toBe(true);
  return (await reply.json()).items as Array<{
    display_name: string; master_identity: string | null; seen_count: number;
    effective_class_values: { volume_offset: number; light_look: string };
    class_origins: { volume_offset: string; light_look: string };
  }>;
}

/** Deleting asks first, and "Gelöscht" brings the title back (#365 point 19). */
async function deleteAndRestore(page: Page, name: string) {
  const link = page.getByRole('link', { name, exact: true });
  await title(page, name);
  await page.getByRole('button', { name: 'Löschen', exact: true }).click();
  await expect(dialog(page)).toContainText('Titel, die gelöscht werden: 1');
  await noSideways(page, 'Löschvorschau');
  await dialog(page).getByRole('button', { name: 'Löschen', exact: true }).click();
  await expect(dialog(page)).toHaveCount(0, { timeout: 15_000 });
  await expect(page.getByRole('status').filter({ hasText: /Seite 3 von/ })).toBeVisible();
  await expect(link).toHaveCount(0);
  await page.getByRole('button', { name: 'Gelöscht und Vorschläge', exact: true }).click();
  const tidy = page.getByRole('dialog', { name: 'Gelöscht und Vorschläge', exact: true });
  await tidy.getByRole('checkbox', { name, exact: true }).check();
  await noSideways(page, 'Gelöscht');
  await tidy.getByRole('button', { name: 'Zurückholen', exact: true }).click();
  await save(page);
  await expect(tidy.getByText('Du hast nichts gelöscht.', { exact: true })).toBeVisible();
  await tidy.getByRole('button', { name: 'Zurück', exact: true }).click();
  await expect(link).toBeVisible();
}

/** A save must leave the person where they were: on page 3, single and joint (#365 point 14). */
async function pageThree(page: Page, width: number) {
  // #365 asks for these steps at 1366 px; the desktop round takes that width for them.
  const usual = page.viewportSize()!;
  if (width === 1280) await page.setViewportSize({ width: 1366, height: 768 });
  const status = page.getByRole('status').filter({ hasText: /Seite \d+ von \d+/ });
  const rows = page.locator('ul[aria-label="Alle Titel"] > li');
  await page.goto(`/#/mediathek?${new URLSearchParams({ app: 'example.archive' })}`);
  await page.getByRole('combobox', { name: 'Titel pro Seite' }).selectOption('25');
  for (const number of [2, 3]) {
    await page.getByRole('button', { name: 'Nächste Seite', exact: true }).click();
    await expect(status).toContainText(`Seite ${number} von`);
  }
  await noSideways(page, 'Mediathek auf Seite 3');
  const names = (await rows.getByRole('link').allInnerTexts()).map(name => name.trim());
  expect(names).toHaveLength(25);

  const began = Date.now();
  await title(page, names[0]!);
  await page.getByRole('spinbutton', { name: 'Lautstärke', exact: true }).fill(String(-(width % 7) - 1));
  await page.getByRole('combobox', { name: 'Medienart', exact: true }).selectOption({ label: 'Serie' });
  const season = String(width % 7 + 1), episode = String(width % 11 + 1);
  await page.getByRole('spinbutton', { name: 'Staffel', exact: true }).fill(season);
  await page.getByRole('spinbutton', { name: 'Folge', exact: true }).fill(episode);
  await checked(page); await save(page);
  await expect(status).toContainText('Seite 3 von');
  await title(page, names[0]!);
  await expect(page.getByRole('spinbutton', { name: 'Staffel', exact: true })).toHaveValue(season);
  await expect(page.getByRole('spinbutton', { name: 'Folge', exact: true })).toHaveValue(episode);
  await page.getByRole('button', { name: 'Bearbeitung abbrechen', exact: true }).click();
  await expect(status).toContainText('Seite 3 von');

  for (const name of names.slice(1, 3)) await page.getByRole('checkbox', { name, exact: true }).check();
  await page.getByRole('button', { name: 'Gemeinsam ändern', exact: true }).click();
  const bulk = page.getByRole('dialog', { name: 'Gemeinsam ändern', exact: true });
  await bulk.getByRole('combobox', { name: 'Was möchtest du ändern?' }).selectOption({ label: 'Beim Abspielen ändern (Lautstärke, Licht, Inhalt)' });
  await bulk.getByRole('combobox', { name: 'Angabe', exact: true }).selectOption({ label: 'Lautstärke' });
  await bulk.getByRole('spinbutton').fill(String(-(width % 7) - 11));
  await checked(page); await save(page);
  await expect(status).toContainText('Seite 3 von');
  await deleteAndRestore(page, names[3]!);
  await page.getByRole('button', { name: 'Vorherige Seite', exact: true }).click();
  await expect(status).toContainText('Seite 2 von');
  console.log(`${width}px: einzeln und gemeinsam auf Seite 3 gespeichert in ${Date.now() - began} ms`);
  await page.getByRole('combobox', { name: 'Titel pro Seite' }).selectOption('50');
  await page.setViewportSize(usual);
}

export async function mediathek(page: Page, width: number) {
  await pageThree(page, width);
  const began = Date.now();
  await page.goto('/#/sources/catalogs');
  await expect(page).toHaveURL(/#\/mediathek$/);
  await expect(page.getByRole('heading', { name: 'Mediathek', exact: true })).toBeVisible();
  await expect(page.getByText('5.000 Titel', { exact: true }).last()).toBeVisible();
  await noSideways(page, 'Mediathek mit 5.000 Titeln');
  console.log(`${width}px: Mediathek mit 5.000 Titeln in ${Date.now() - began} ms`);

  await page.getByRole('combobox', { name: 'Nach App filtern' }).selectOption({ label: `Filmfunke ${width}` });
  const search = page.getByRole('searchbox', { name: 'Titel, Künstler oder Serie suchen' });
  await search.fill(FILM);
  const movie = page.locator('li').filter({ has: page.getByRole('link', { name: FILM, exact: true }) });
  await expect(movie).toContainText('Film');
  await expect(movie).toContainText(`Filmfunke ${width}`);
  await search.fill('Inseln');
  await expect(page.getByRole('link', { name: SERIES, exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Unter den Inseln', exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: 'An der Mole', exact: true })).toHaveCount(0);

  await page.goto(library(appId(width), SERIES, 'series'));
  await expandSeries(page);
  await season(page, 1);
  await season(page, 2);
  await expect(page.getByRole('link', { name: 'Unter den Inseln', exact: true })).toBeVisible();
  const order = await page.locator('ul[aria-label="Alle Titel"]').getByRole('link').allTextContents();
  expect(order.indexOf('Wind überm Steg')).toBeLessThan(order.indexOf('An der Mole'));
  await title(page, SERIES);
  await page.getByRole('combobox', { name: 'Lichtwahl', exact: true }).selectOption({ label: 'Sanft' });
  await checked(page);
  await save(page);

  await page.goto(library(appId(width), SERIES, 'series'));
  await expandSeries(page); await season(page, 1);
  await title(page, 'Wind überm Steg');
  const volume = page.getByRole('spinbutton', { name: 'Lautstärke', exact: true });
  const light = page.getByRole('combobox', { name: 'Lichtwahl', exact: true });
  await expect(page.getByText('Sanft · Vom Haupttitel übernommen', { exact: true })).toBeVisible();
  await volume.fill('-3');
  await light.selectOption({ label: 'Standard' });
  const mediaKind = page.getByRole('combobox', { name: 'Medienart', exact: true });
  await mediaKind.selectOption({ label: 'Serie' });
  const multi = await checked(page);
  await expect(multi).toContainText('Lichtwahl');
  await expect(multi).toContainText('Lautstärke');
  await expect(multi).toContainText('Medienart');
  await page.keyboard.press('Escape');
  await expect(multi).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Änderungen prüfen', exact: true })).toBeFocused();
  await expect(volume).toHaveValue('-3');
  await expect(light).toHaveValue('"standard"');
  await checked(page); await save(page);

  await page.goto(library(appId(width), SERIES, 'series'));
  await expandSeries(page); await season(page, 1);
  await title(page, 'Wind überm Steg');
  await expect(volume).toHaveValue('-3');
  await expect(light).toHaveValue('"standard"');
  await expect(mediaKind).toHaveValue('series');
  await page.getByRole('button', { name: 'Lichtwahl zurücksetzen', exact: true }).click();
  await page.getByRole('button', { name: 'Medienart zurücksetzen', exact: true }).click();
  await checked(page); await save(page);
  const episode = (await family(page, appId(width), 'Wind überm Steg'))[0]!;
  expect(episode.effective_class_values).toMatchObject({ volume_offset: -3, light_look: 'soft' });
  expect(episode.class_origins).toMatchObject({ volume_offset: 'explicit', light_look: 'inherited' });

  await page.getByRole('link', { name: 'Apps und Geräte', exact: true }).click();
  await page.getByRole('link', { name: new RegExp(`^Filmfunke ${width}`) }).click();
  await expect(page.getByRole('heading', { name: `Filmfunke ${width}`, exact: true })).toBeVisible();
  await volume.fill('-5');
  await checked(page); await save(page);
  await page.getByRole('link', { name: 'Mediathek', exact: true }).last().click();
  const appRows = await family(page, appId(width), '');
  expect(appRows).toHaveLength(5);
  for (const row of appRows) expect(row.effective_class_values.volume_offset).toBe(row.display_name === 'Wind überm Steg' ? -3 : -5);
  await expect.poll(async () => {
    const reply = await page.request.get(`/api/v1/contracts/media.walk_volume_${width}`);
    expect(reply.ok()).toBe(true);
    return (await reply.json()).fields.value.value;
  }).toBe(-5);

  await page.goto(library(musicId(width), SONG, 'music,music_video'));
  const bulk = () => page.getByRole('dialog', { name: 'Gemeinsam ändern', exact: true });
  for (const name of VERSIONS) await page.getByRole('checkbox', { name, exact: true }).check();
  await page.getByRole('button', { name: 'Gemeinsam ändern', exact: true }).click();
  await bulk().getByRole('button', { name: 'Haupttitel wählen', exact: true }).click();
  const picker = page.getByRole('dialog', { name: 'Haupttitel wählen', exact: true });
  await picker.getByRole('searchbox').fill(SONG);
  await picker.getByRole('button', { name: new RegExp(`^${SONG} Musik`) }).click();
  await checked(page); await save(page);
  await expect(page.getByRole('link', { name: SONG, exact: true })).toBeVisible();
  const grouped = await family(page, musicId(width), SONG);
  expect(grouped.filter(row => row.master_identity)).toHaveLength(3);

  const music = page.getByRole('button', { name: `${SONG} auf- oder zuklappen`, exact: true });
  if (await music.getAttribute('aria-expanded') === 'false') await music.click();
  for (const name of VERSIONS) await page.getByRole('checkbox', { name, exact: true }).check();
  await page.getByRole('button', { name: 'Gemeinsam ändern', exact: true }).click();
  await bulk().getByRole('combobox', { name: 'Was möchtest du ändern?' }).selectOption({ label: 'Aus Gruppe lösen' });
  await checked(page); await save(page);
  const detached = await family(page, musicId(width), SONG);
  expect(detached).toHaveLength(4);
  expect(detached.every(row => !row.master_identity && row.seen_count === 1)).toBe(true);
}
