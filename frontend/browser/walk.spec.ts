import { appendFileSync } from 'node:fs';
import { expect, test, type Page, type Request, type Response, type Route } from '@playwright/test';
import { noSideways, SIZES } from './acceptance';
import { mediathek } from './mediathek';

/**
 * The walk over all pages (#346): from the overview along every link, on the phone and on the
 * PC, against the real server with an invented household (dev/workbench_household.py). It looks
 * for crashes, internal values and statements that contradict each other. It needs PostgreSQL:
 * TEST_DATABASE_DSN names an isolated *_test server, as in .github/workflows/browser-firefox.yml.
 */
const HOUSE = 'http://127.0.0.1:4176';
const START = ['/', '/contracts/list/all', '/contracts/new', '/contracts/rooms', '/sources/devices', '/sources/rooms', '/sources/freshness', '/sources/catalogs', '/mediathek', '/mediathek/apps', '/sources/bindings', '/sources/dependencies', '/sources/technical', '/mailbox/calendar', '/day-phase', '/day-phase/edit', '/day-phase/year', '/day-phase/phases', '/day-phase/people', '/tools', '/tools/new', '/tools/usable', '/tools/changes', '/tools/limits', '/changes/drafts', '/changes/versions', '/changes/waiting', '/changes/ai', '/import-export', '/import-export/read', '/jobs', '/events', '/arrange', '/attention', '/settings', '/settings/people', '/settings/system', '/settings/installation', '/settings/connections', '/settings/notifications', '/settings/retention', '/settings/appearance', '/settings/keys', '/settings/expert', '/settings/log', '/settings/operations', '/settings/diagnostics', '/templates/own', '/contracts/relations/graph', '/catalog-care'];
/** Pages for experts name things as the files do; there only broken values count. */
const EXPERT = /^\/(settings\/(expert|log|operations|diagnostics|keys|system\/all|installation\/all|connections\/all)|templates|contracts\/relations|catalog-care|changes\/all|import-export|sources\/(technical|bindings|dependencies|freshness\/all|catalogs\/all))|\/all$|\/(technical|text)$/;
const BROKEN = [/\bundefined\b/, /\bNaN\b/, /\[object \w+\]/, /\bInvalid Date\b/, /\b(?:ux|codes|alpha\d+|b\d+|features|extensions|field)\.[a-z]\w*(?:\.\w+)*/, /\{[a-z]\w*\}/];
const INTERNAL = [/\b[a-z]+(?:_[a-z0-9]+)+\b/i, /\b\d{4}-\d\d-\d\dT\d\d:\d\d/, /\b(?:room|presence|own|test|source|binding|synthetic)\.[a-z]\w*/, /\b(?:null|true|false|unknown|valid|healthy|degraded|unresolved)\b/];
const SAME_KIND = 2;

/** One example per kind of page: ids shrink to what tells kinds apart. */
const kindOf = (path: string) => path.split('?')[0]!.split('/').map(part => { const word = decodeURIComponent(part); return /^[0-9a-f-]{20,}$/.test(word) ? '*' : word.includes('@') ? '*@' : word.includes('.') ? '*.' + word.split('.').at(-1) : /\d/.test(word) ? '*' : word; }).join('/');

/** What a person reads; typed and technical text (fields, code, file contents) is left out. */
const words = (page: Page) => page.evaluate(() => {
  const skip = 'code,pre,textarea,input,select,script,style,svg,[data-technical]';
  const walker = document.createTreeWalker(document.querySelector('main') ?? document.body, NodeFilter.SHOW_TEXT);
  const found: string[] = [];
  while (walker.nextNode()) { const parent = walker.currentNode.parentElement; if (parent && !parent.closest(skip) && parent.checkVisibility()) { const text = walker.currentNode.textContent!.trim(); if (text) found.push(text); } }
  return found;
});

/** What two pages say about the same thing: the answer of a contract, how much needs a person, a silent source. */
const statements = (page: Page) => page.evaluate(() => {
  const text = (element: Element | null | undefined) => element?.textContent?.trim() ?? '';
  const target = (row: Element, start: string) => { const to = row.getAttribute('href')?.split('#')[1] ?? ''; return to.startsWith(start) ? decodeURIComponent(to.slice(start.length)) : ''; };
  const main = document.querySelector('main')!; const at = decodeURIComponent(location.hash.slice(1)); const found: [string, string][] = [];
  if (at === '/contracts/list/all') for (const row of main.querySelectorAll('a.ux-row')) { const id = target(row, '/contracts/view/'); const value = text(row.querySelector('.ux-row-value')); if (id && value) found.push([`answer ${id}`, value]); }
  const own = /^\/contracts\/view\/([^/?]+)$/.exec(at)?.[1];
  if (own && main.querySelector('.ux-big')) found.push([`answer ${own}`, text(main.querySelector('.ux-big'))]);
  if (at === '/') { const all = /Alle ansehen: (\d+)/.exec(text(main))?.[1]; if (all) found.push(['needs', all]); }
  if (at === '/attention') { found.push(['needs', String(main.querySelectorAll('.ux-rows > .ux-row').length)]); }
  if (at === '/attention' || at === '/sources/devices') for (const row of main.querySelectorAll('a.ux-row')) { const id = target(row, '/sources/devices?source_id='); const small = text(row.querySelector('.ux-small')); if (id && /^(Noch keine Meldung|Hier fehlt deine Angabe)/.test(small)) found.push([`silent ${id}`, small]); }
  return found;
});

async function ready() {
  await expect.poll(async () => {
    const answer = await fetch(`${HOUSE}/api/v1/info`).catch(() => undefined);
    const info = answer?.ok ? await answer.json() as { server_time: string } : undefined;
    return info ? Date.now() - Date.parse(info.server_time) < 60_000 : false;
  }, { timeout: 240_000, intervals: [1000] }).toBe(true);
}

const WALK_SIZES = [...SIZES.filter(item => item.width !== 768), { width: 1920, height: 1080 }];
for (const size of WALK_SIZES) test.describe(`walk ${size.width}px`, () => {
  test.use({ baseURL: HOUSE, viewport: size, colorScheme: 'dark', locale: 'de-DE' });

  test.skip(!process.env.TEST_DATABASE_DSN, 'TEST_DATABASE_DSN is not set');
  test('no crash, no internal value, no contradiction on any page', async ({ page }) => {
    test.setTimeout(900_000);
    await ready();
    const faults: string[] = [];
    let here = '';
    page.on('pageerror', error => faults.push(`${here}: crash: ${error.message}`));
    page.on('console', message => { if (message.type() === 'error' && !/Failed to load resource/.test(message.text())) faults.push(`${here}: console: ${message.text().slice(0, 200)}`); });
    // The walk asks faster than any person; the app then waits as the server tells it (429) and goes on.
    // Leaving a page calls off its question; one that is answered in that moment has nothing left to call off (409).
    const late = (response: Response) => response.status() === 409 && response.request().method() === 'DELETE' && response.url().includes('/work/jobs/');
    page.on('response', response => { if (response.status() >= 400 && response.status() !== 429 && !late(response)) faults.push(`${here}: ${response.status()} ${new URL(response.url()).pathname}`); });
    let open = 0; let quietSince = 0;
    const own = (url: string, type: string) => url.startsWith(HOUSE) && ['fetch', 'xhr', 'script'].includes(type) && !/\/(stream|events)\b/.test(url);
    page.on('request', request => { if (own(request.url(), request.resourceType())) open++; });
    const over = (request: Request) => { if (own(request.url(), request.resourceType())) { open--; quietSince = Date.now(); } };
    page.on('requestfinished', over); page.on('requestfailed', over);
    // A page that keeps rewriting its own address is caught before the browser stops it.
    await page.addInitScript(() => { const counted = window as unknown as { moves: number }; counted.moves = 0; for (const name of ['pushState', 'replaceState'] as const) { const real = history[name].bind(history); history[name] = (data: unknown, unused: string, url?: string | URL | null) => { counted.moves++; real(data, unused, url); }; } });
    const moves = () => page.evaluate(() => (window as unknown as { moves?: number }).moves ?? 0).catch(() => 0);
    const waiting = [...START]; const kinds = new Map<string, number>(); const seen = new Set<string>();
    const said = new Map<string, [string, string]>();
    while (waiting.length) {
      const path = waiting.shift()!;
      const kind = kindOf(path);
      if (seen.has(path) || (kinds.get(kind) ?? 0) >= SAME_KIND) continue;
      seen.add(path); kinds.set(kind, (kinds.get(kind) ?? 0) + 1); here = path;
      const began = Date.now(); const before = await moves(); quietSince = began;
      await page.goto(`/#${path}`);
      await expect(page.locator('h1').first()).toBeVisible({ timeout: 20_000 }).catch(() => faults.push(`${path}: no heading`));
      await expect.poll(() => open <= 0 && Date.now() - quietSince > 150, { timeout: 15_000, intervals: [50] }).toBe(true).catch(() => faults.push(`${path}: never quiet`));
      await expect(page.getByText(/^(Lädt …|Ich sehe gerade nach …)$/)).toHaveCount(0, { timeout: 15_000 }).catch(() => faults.push(`${path}: still loading`));
      const took = Date.now() - began;
      if (took > 8000) faults.push(`${path}: ${took} ms`);
      const moved = await moves() - before;
      if (moved > 10) faults.push(`${path}: rewrote its address ${moved} times`);
      const text = await words(page);
      for (const [about, statement] of await statements(page)) {
        const [first, where] = said.get(about) ?? [statement, path];
        if (first !== statement) faults.push(`${about}: „${first}“ on ${where}, „${statement}“ on ${path}`);
        said.set(about, [first, where]);
      }
      if (process.env.WALK_TEXT) appendFileSync(`${process.env.WALK_TEXT}-${size.width}.txt`, `\n=== ${path}\n${text.join('\n')}\n`);
      if (text.some(line => line.includes('Dieser Bereich konnte nicht angezeigt werden'))) faults.push(`${path}: broken area`);
      for (const line of text) for (const rule of EXPERT.test(path) ? BROKEN : [...BROKEN, ...INTERNAL]) { const hit = rule.exec(line); if (hit) faults.push(`${path}: internal „${hit[0]}“ in „${line.slice(0, 100)}“`); }
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      if (wide > 1) faults.push(`${path}: ${wide}px too wide`);
      waiting.push(...await page.evaluate(() => [...document.querySelectorAll<HTMLAnchorElement>('a[href*="#/"]')].filter(link => link.origin === location.origin).map(link => link.hash.slice(1))));
    }
    // Eleven thousand answers of one contract within the week. The time is a goal, the page itself a must.
    await page.goto('/#/contracts/view/room.office.climate_dew_point?view=history');
    const week = page.getByRole('button', { name: '7 Tage' }); await week.click(); const asked = Date.now();
    await expect(week).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByRole('img', { name: 'Verlauf: Wert' })).toBeVisible({ timeout: 30_000 }).catch(() => faults.push('the week shows no chart')); // told together with what the walk found
    console.log(`${size.width}px: a week with 11,000 answers in ${Date.now() - asked} ms`);
    console.log(`${size.width}px: ${seen.size} pages of ${kinds.size} kinds`);
    expect([...new Set(faults)]).toEqual([]);
    expect(kinds.size).toBeGreaterThan(200);
    expect(said.size).toBeGreaterThan(100);
  });

  test('plugin identifier remains a snapshot key after a rename', async ({ page }) => {
    test.setTimeout(300_000);
    await ready();
    const key = 'room.living.brightness';
    const alias = `walk.renamed_${size.width}`;
    await page.goto(`/#/contracts/view/${key}/identity`);
    await page.getByRole('textbox', { name: /^Neuer Rufname/ }).fill(alias);
    await page.getByRole('button', { name: 'Folgen prüfen' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Jetzt ändern' }).click();
    // The dialog closes once the name is saved; "Gilt jetzt" already stands there before.
    await expect(page.getByRole('dialog')).toHaveCount(0);
    // The label alone is visible even before the save. Wait for the newly committed name.
    const active = page.locator('.ux-row').filter({ has: page.getByText('Gilt jetzt', { exact: true }) });
    await expect(active).toBeVisible();
    await expect(active).toContainText(alias);
    const current = await page.request.get(`/api/v1/registry/objects/contract/${key}/identity`);
    expect(await current.json()).toMatchObject({ identifier: alias });

    await page.goto(`/#/contracts/view/${key}`);
    const value = page.getByText('Kennung für Plugins', { exact: true }).locator('..').locator('code');
    await expect(value).toHaveText(key);
    const snapshot = await page.request.get('/api/v1/snapshot');
    const { contracts } = await snapshot.json();
    expect(Object.keys(contracts)).toContain(await value.innerText());
    expect(Object.keys(contracts)).not.toContain(alias);
  });
});

test.use({ baseURL: HOUSE, locale: 'de-DE' });

test('Mediathek mit echter Vorschau und PostgreSQL', async ({ page }) => {
  test.skip(!process.env.TEST_DATABASE_DSN, 'TEST_DATABASE_DSN is not set');
  test.setTimeout(300_000);
  page.setDefaultTimeout(30_000);
  await ready();
  for (const size of WALK_SIZES) await test.step(`${size.width}px`, async () => {
    await page.setViewportSize(size);
    await mediathek(page, size.width);
  });
});

/** #365 point 13: pin at the contract, order it, find it again after loading anew. */
test('angeheftete Verträge stehen auf der Übersicht', async ({ page }) => {
  test.setTimeout(300_000);
  page.setDefaultTimeout(30_000);
  await ready();
  const { contracts } = await (await page.request.get(`${HOUSE}/api/v1/snapshot`)).json();
  const ids = ['room.living.brightness', ...Object.keys(contracts).filter(id => id !== 'room.living.brightness')].slice(0, 2);
  const pinned = page.locator('section', { has: page.getByRole('heading', { name: 'Gerade bei dir', exact: true }) }).locator('.ux-rows .ux-row-main');
  const firstLines = async () => (await pinned.allInnerTexts()).map(text => text.split('\n')[0]!.trim());
  for (const size of [{ width: 1366, height: 768 }, { width: 360, height: 780 }]) await test.step(`${size.width}px`, async () => {
    await page.setViewportSize(size);
    const titles: string[] = [];
    for (const id of ids) {
      await page.goto(`/#/contracts/view/${id}`);
      await page.getByRole('button', { name: 'An die Übersicht anheften', exact: true }).click();
      await expect(page.getByRole('button', { name: 'Von der Übersicht lösen', exact: true })).toBeVisible();
      titles.push((await page.getByRole('heading', { level: 1 }).innerText()).trim());
      await noSideways(page, `Angehefteter Vertrag ${id}`);
    }
    await page.goto('/#/');
    await expect.poll(async () => (await firstLines()).filter(line => titles.includes(line))).toEqual(titles);
    await page.getByRole('button', { name: 'Auswahl ändern', exact: true }).click();
    const dialog = page.getByRole('dialog', { name: 'Gerade bei dir', exact: true });
    await dialog.getByRole('button', { name: `${titles[1]} nach oben`, exact: true }).click();
    await expect(dialog.getByText(`${titles[1]} steht jetzt an Stelle 1.`)).toBeAttached();
    await noSideways(page, 'Auswahl ändern');
    await dialog.getByRole('button', { name: 'Fertig', exact: true }).click();
    await page.reload();
    await expect.poll(async () => (await firstLines())[0]).toBe(titles[1]);
    await noSideways(page, 'Übersicht mit angehefteten Verträgen');
    await page.getByRole('button', { name: 'Auswahl ändern', exact: true }).click();
    for (let left = ids.length; left > 0; left--) {
      await expect(dialog.getByRole('listitem')).toHaveCount(left);
      await dialog.getByRole('button', { name: 'Von der Übersicht lösen', exact: true }).first().click();
    }
    await expect(dialog.getByRole('listitem')).toHaveCount(0);
    await dialog.getByRole('button', { name: 'Fertig', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Auswahl ändern', exact: true })).toHaveCount(0);
  });
});

/** #365 point 21: what disappears is said first and large; the real file, one removal added to the answer. */
test('Datei einlesen nennt, was verschwindet', async ({ page }) => {
  test.setTimeout(300_000);
  page.setDefaultTimeout(30_000);
  await ready();
  // A preview that takes longer comes back as a job; its result is fetched on a second way.
  const withRemoval = async (route: Route) => {
    const reply = await route.fetch(); const body = reply.status() === 200 ? await reply.json() : null;
    if (typeof body?.plan_digest !== 'string') return route.fulfill({ response: reply });
    await route.fulfill({ response: reply, json: { ...body, removed: body.only_add ? [] : ['contracts:room.living.brightness', 'sources:synthetic.gone'] } });
  };
  await page.route('**/api/v1/portable/preview', withRemoval);
  await page.route('**/api/v1/work/jobs/*/result*', withRemoval);
  for (const size of [{ width: 1366, height: 768 }, { width: 360, height: 780 }]) await test.step(`${size.width}px`, async () => {
    await page.setViewportSize(size);
    await page.goto('/#/');
    // Asked from the page itself, as the page to save a file does.
    const exported = await page.evaluate(async () => {
      const revision = (await (await fetch('/api/v1/registry/active')).json()).revision;
      const reply = await fetch('/api/v1/portable/export', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ expected_active_revision: revision }) });
      return { ok: reply.ok, status: reply.status, text: await reply.text() };
    });
    expect(exported.ok, `${exported.status} ${exported.text.slice(0, 200)}`).toBe(true);
    await page.goto('/#/import-export/read');
    await page.getByLabel('Datei auswählen').setInputFiles({ name: 'synthetic.json', mimeType: 'application/json', buffer: Buffer.from(exported.text) });
    await page.getByRole('button', { name: 'Prüfen', exact: true }).click();
    // After the whole walk this preview reads a large house; on a slow machine that takes a while.
    await expect(page.getByRole('heading', { name: '2 Einträge verschwinden', exact: true })).toBeVisible({ timeout: 180_000 });
    const sure = page.getByRole('checkbox', { name: 'Ja, diese 2 Einträge entfernen', exact: true });
    await expect(page.getByRole('button', { name: 'Weiter zum Speichern', exact: true })).toBeDisabled();
    await noSideways(page, 'Datei einlesen mit Entfernen');
    await sure.check();
    await expect(page.getByRole('button', { name: 'Weiter zum Speichern', exact: true })).toBeEnabled();
    await page.getByRole('combobox', { name: 'Was soll passieren?' }).selectOption({ label: 'Nur hinzufügen' });
    await expect(page.getByRole('heading', { name: '2 Einträge verschwinden', exact: true })).toHaveCount(0, { timeout: 180_000 });
    await noSideways(page, 'Datei einlesen nur hinzufügen');
  });
  // A result may still be on its way when the walk is done; that must not count as an error.
  await page.unrouteAll({ behavior: 'ignoreErrors' });
});
