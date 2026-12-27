import { mkdirSync } from 'node:fs';
import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';

/**
 * UX-Grundpaket (#307): the browser matrix of UX §12 at 360, 768 and 1280 px, plus a narrow
 * Home Assistant frame. Synthetic data only. Screenshots go to test-results/ux-matrix/.
 */
const SHOTS = 'test-results/ux-matrix';
const WEIGHTS = [[110, 111, 110, 111, 126, 142, 72, 71, 142, 89, 89, 267], [1, 1, 1, 1.2, 1.4, 0.7, 0.7, 1, 1, 1, 2.6, 1.4], [188, 126, 157, 54, 54, 108, 107, 108, 354, 61, 61, 62]];
const PHASES = ['early_morning', 'morning', 'late_morning', 'forenoon', 'midday', 'afternoon', 'late_afternoon', 'early_evening', 'evening', 'late_evening', 'early_night', 'night'];

async function synthetic(page: Page, pluginId?: string) {
  const longName = 'Synthetic entry 000 with a long display name that stays readable in the Home Assistant panel';
  const capabilities = JSON.parse(readFileSync('test/fixtures/capabilities.json', 'utf8'));
  const boolean = { type: 'bool', required: true, physical_state: false };
  const contracts: Record<string, unknown>[] = Array.from({ length: 30 }, (_, index) => ({ contract_id: `synthetic.${String(index).padStart(3, '0')}`, display_name: index === 0 ? longName : `Synthetic entry ${String(index).padStart(3, '0')}`, type_id: 'synthetic.echo', type_version: 1, enabled: true, inputs: [], parameters: {} }));
  contracts.push({ contract_id: 'synthetic.phase', display_name: 'Synthetic day phase', type_id: 'day.phase', type_version: 2, enabled: true, inputs: [], parameters: {} });
  const sources = pluginId ? [{ source_id: 'source.test', display_name: 'Synthetic switch', value_schema: boolean }] : [];
  if (pluginId) {
    contracts[1]!.contract_id = pluginId;
    for (const index of [1, 2]) contracts[index]!.inputs = [{ name: 'power', ref: 'source.test' }];
    contracts[3]!.inputs = [{ name: 'power', ref: `${pluginId}.value` }];
  }
  const config = { config_schema_version: 1, dependencies: [], sources, bindings: [], catalogs: [], contracts, definitions: [{ type_id: 'synthetic.echo', type_version: 1, language_version: 1, inputs: [], schema: { fields: { value: boolean }, available_projection: ['value'] }, outputs: { value: { op: 'literal', value: true, schema: boolean } } }] };
  const active = { revision: 1, checksum: 'synthetic', config, created_at: '2032-04-05T12:00:00Z' };
  const day = (date: string) => ({ available: true, kind: 'day', date, standard: WEIGHTS, sunrise: `${date}T05:15:41+02:00`, sunset: `${date}T21:33:00+02:00`, season: 0.98, phases: PHASES.map((phase, index) => ({ index, phase, main: 'day', start: `${date}T${String(index).padStart(2, '0')}:10:00+02:00`, end: `${date}T${String(index + 1).padStart(2, '0')}:10:00+02:00`, minutes: 60 })) });
  const year = { available: true, kind: 'year', year: 2032, minimum_minutes: 30, days: 366, clock_changes: ['2032-03-28', '2032-10-31'], problem_count: 0, problems: [], ok: true, phases: PHASES.map(phase => ({ phase, earliest: { date: '2032-06-21', value: 300 }, latest: { date: '2032-12-21', value: 1500 }, shortest: { date: '2032-03-01', value: 40 }, longest: { date: '2032-09-01', value: 200 } })) };
  await page.route('**/api/v1/**', async route => {
    const name = new URL(route.request().url()).pathname.split('/api/v1/')[1];
    let data: unknown = {};
    if (name === 'setup/status') data = { phase: 'completed', onboarding_complete: true, database_configured: true, installation_id: 'synthetic-installation' };
    else if (name === 'info') data = { version: 'synthetic', object_storage: true, installation_id: 'synthetic-installation', epoch_id: 'synthetic-epoch', server_time: '2032-04-05T12:00:00Z' };
    else if (name === 'capabilities') data = capabilities;
    else if (name === 'ha/entities') data = { items: [], next_cursor: null };
    else if (name === 'registry/adopted') data = { collections: {}, catalogs: {}, versions: [] };
    else if (name === 'registry/active') data = active;
    else if (name === 'registry/active/export') data = config;
    else if (name === 'registry/revisions') data = [active, { ...active, revision: 2 }];
    else if (name === 'registry/drafts' || name === 'catalogs' || name === 'sources/current') data = [];
    else if (name?.startsWith('registry/objects/contract/')) data = { row_version: 1, payload: contracts.find(contract => contract.contract_id === decodeURIComponent(name.split('/').at(-1)!)) };
    else if (name === 'editorial') data = { items: contracts.map(contract => ({ object: { kind: 'contract', id: contract.contract_id }, editorial_version: 1, category: 'media', room: { mode: 'none', area_id: null, name: '', icon: 'mdi:home', missing: false } })), draft_items: [] };
    else if (name?.startsWith('history/query/')) data = { items: [], next_cursor: null };
    else if (name === 'diagnostics/problems') data = { problems: [] };
    else if (name === 'day-phase/plan') { const body = route.request().postDataJSON() as { kind: string; date?: string }; data = body.kind === 'year' ? year : day(body.date ?? '2032-06-21'); }
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(data) });
  });
  await page.routeWebSocket('**/api/v1/ws', socket => {
    socket.onMessage(message => {
      const value = JSON.parse(String(message));
      if (value.type === 'hello') socket.send(JSON.stringify({ type: 'welcome', installation_id: 'synthetic-installation' }));
      if (value.type === 'subscribe') socket.send(JSON.stringify({ type: 'snapshot', epoch_id: 'synthetic-epoch', publication_seq: 1, registry_revision: 1, contracts: {} }));
    });
  });
  return longName;
}

const widths = [{ name: 'phone', width: 360, height: 780 }, { name: 'tablet', width: 768, height: 1024 }, { name: 'desktop', width: 1280, height: 800 }, { name: 'ha-frame', width: 560, height: 720 }];
const pages = [['overview', '/'], ['contracts', '/contracts/list/all'], ['detail', '/contracts/view/synthetic.000'], ['sources', '/sources/devices'], ['mailbox', '/mailbox/calendar'], ['day-today', '/day-phase'], ['day-edit', '/day-phase/edit'], ['day-year', '/day-phase/year'], ['drafts', '/changes/drafts'], ['versions', '/changes/versions'], ['files', '/import-export'], ['system', '/settings/system'], ['appearance', '/settings/appearance'], ['expert', '/settings/expert']] as const;

test.beforeAll(() => mkdirSync(SHOTS, { recursive: true }));

for (const size of widths) {
  test.describe(`${size.name} ${size.width}px`, () => {
    test.use({ viewport: { width: size.width, height: size.height } });
    for (const [label, path] of pages) {
      test(`${label} fits without horizontal scrolling`, async ({ page }) => {
        await synthetic(page);
        await page.goto(`/#${path}`);
        await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible();
        await page.waitForLoadState('networkidle');
        const overflow = await page.evaluate(() => ({ page: document.documentElement.scrollWidth - window.innerWidth, main: (document.getElementById('main')?.scrollWidth ?? 0) - (document.getElementById('main')?.clientWidth ?? 0) }));
        expect(overflow.page, 'page').toBeLessThanOrEqual(1);
        expect(overflow.main, 'main').toBeLessThanOrEqual(1);
        await page.screenshot({ path: `${SHOTS}/${size.name}-${label}.png` });
      });
    }
  });
}

test.describe('phone 360px · controls, dialogs and focus', () => {
  test.use({ viewport: { width: 360, height: 780 } });

  test('the dialog "Mehr" opens by keyboard, closes with Escape and returns the focus', async ({ page }) => {
    await synthetic(page);
    await page.goto('/#/contracts/list/all');
    await expect(page.getByRole('button', { name: 'Menü' })).toHaveCount(0);
    const areas = page.getByRole('navigation', { name: 'Bereiche von Prisma' });
    const opener = areas.getByRole('button', { name: 'Mehr' });
    await opener.focus();
    await page.keyboard.press('Enter');
    const dialog = page.getByRole('dialog');
    await expect(dialog).toBeVisible();
    await expect(async () => { const box = await dialog.boundingBox(); expect(box!.width).toBeGreaterThanOrEqual(340); expect(box!.x).toBeGreaterThanOrEqual(0); expect(box!.x + box!.width).toBeLessThanOrEqual(360); }).toPass();
    await page.screenshot({ path: `${SHOTS}/phone-menu-dialog.png` });
    await page.keyboard.press('Escape');
    await expect(dialog).toHaveCount(0);
    await expect(opener).toBeFocused();
    // #322: the areas of Prisma stand on top; "Mehr" spells all of them out.
    await opener.press('Enter');
    await expect(dialog.getByRole('link')).toHaveText(['Übersicht', 'Verträge', 'Quellen', 'Mediathek', 'Mailbox', 'Tagesphase', 'Werkzeuge', 'Änderungen', 'Einstellungen']);
    await dialog.getByRole('link', { name: 'Tagesphase' }).click();
    await expect(page).toHaveURL(/#\/day-phase$/);
    await expect(dialog).toHaveCount(0);
    await expect(areas.getByRole('link', { name: 'Tagesphase' })).toHaveAttribute('aria-current', 'page');
  });

  test('section tabs keep every section reachable under "Mehr" with the active one visible', async ({ page }) => {
    // #323: the settings have no second tab row any more; the three full source views still do.
    await synthetic(page);
    await page.setViewportSize({ width: 280, height: 780 });
    await page.goto('/#/sources/dependencies');
    const tabs = page.getByRole('navigation', { name: 'Bereiche', exact: true });
    await expect(tabs.getByRole('link', { name: 'Abhängigkeiten' })).toHaveAttribute('aria-current', 'page');
    const more = tabs.getByRole('button', { name: /Mehr/ });
    await expect(more).toBeVisible();
    await more.click();
    await expect(page.getByRole('menuitem', { name: 'Verknüpfungen' })).toBeVisible();
    await expect(page.getByRole('menu')).not.toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
    await page.screenshot({ path: `${SHOTS}/phone-tabs-more.png` });
    await page.keyboard.press('Escape');
    await expect(page.getByRole('menu')).toHaveCount(0);
  });

  test('interactive controls are at least 44 px tall', async ({ page }) => {
    await synthetic(page);
    for (const path of ['/', '/contracts/list/all', '/day-phase/edit', '/changes/drafts', '/settings/appearance']) {
      await page.goto(`/#${path}`);
      await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible();
      await page.waitForLoadState('networkidle');
      const small = await page.evaluate(() => [...document.querySelectorAll<HTMLElement>('button, select, input:not([type=hidden]):not(.sr-only), [role=tab], [role=menuitem], nav a')]
        .filter(element => { const box = element.getBoundingClientRect(); const style = getComputedStyle(element); return box.width > 0 && box.height > 0 && style.visibility !== 'hidden' && !element.closest('[aria-hidden=true]') && !element.classList.contains('sr-only') && box.height < 43.5; })
        .map(element => `${element.tagName.toLowerCase()} "${(element.getAttribute('aria-label') ?? element.textContent ?? '').trim().slice(0, 40)}" ${Math.round(element.getBoundingClientRect().height)}px`));
      expect(small, path).toEqual([]);
    }
  });

  test('day phase: zero is refused at the field, all three forms are reachable and the draft survives a tab change', async ({ page }) => {
    await synthetic(page);
    await page.goto('/#/day-phase/edit');
    const first = page.getByRole('textbox', { name: 'Teile für Frühmorgen' });
    await expect(first).toHaveValue('110');
    for (const form of ['Übergang', 'Winter', 'Sommer']) { await page.getByRole('button', { name: form, exact: true }).click(); await expect(page.getByRole('textbox')).toHaveCount(12); }
    await first.fill('0');
    await expect(page.getByText('Diese Phase braucht Zeit – gib eine Zahl größer als null ein.').first()).toBeVisible();
    await expect(first).toHaveAttribute('aria-invalid', 'true');
    await page.screenshot({ path: `${SHOTS}/phone-day-edit-error.png` });
    await first.fill('120,5');
    // #322: the check runs as soon as the year page opens.
    await page.getByRole('button', { name: 'Jahr prüfen' }).click();
    await expect(page.getByRole('heading', { level: 1, name: 'Jahresvorschau' })).toBeVisible();
    await expect(page.getByText(/366 Tage/).first()).toBeVisible();
    await page.getByRole('link', { name: 'Zeiten ändern' }).last().click();
    await expect(page.getByRole('textbox', { name: 'Teile für Frühmorgen' })).toHaveValue('120,5');
    await expect(page.getByText(/Das Jahr 2032 ist mit diesen Werten geprüft/)).toBeVisible();
  });

  test('"Kennung ändern" previews and saves on its own page and restores focus', async ({ page }) => {
    await synthetic(page);
    let identifier = 'synthetic.001';
    let proposed = '';
    const past: string[] = [];
    await page.route('**/registry/objects/contract/synthetic.001/identity**', async route => {
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith('/preview')) {
        proposed = route.request().postDataJSON().identifier;
        await route.fulfill({ json: { preview_id: 'synthetic-preview', old: identifier, new: proposed, users: [], keeps_projection: true } });
      } else if (path.endsWith('/save')) {
        expect(route.request().postDataJSON().preview_id).toBe('synthetic-preview');
        past.unshift(identifier);
        identifier = proposed;
        await route.fulfill({ json: { identifier } });
      } else if (path.endsWith('/names')) {
        await route.fulfill({ json: { names: past } });
      } else {
        await route.fulfill({ json: { identifier } });
      }
    });
    // #322: the row menu of the old list became "Mehr" on the contract itself.
    await page.goto('/#/contracts/view/synthetic.001');
    const more = page.getByRole('main').getByRole('button', { name: /^Mehr/ });
    await more.focus();
    await page.keyboard.press('Enter');
    const menu = page.getByRole('dialog', { name: /^Mehr für/ });
    await expect(menu).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(menu).toHaveCount(0);
    await expect(more).toBeFocused();
    await page.keyboard.press('Enter');
    await menu.getByRole('button', { name: /^Kennung ändern/ }).press('Enter');
    await expect(page.getByRole('heading', { level: 1, name: 'Kennung ändern' })).toBeVisible();

    const field = page.getByRole('textbox', { name: /^Neuer Rufname/ });
    const check = page.getByRole('button', { name: 'Folgen prüfen' });
    await field.fill('synthetic.new');
    await check.press('Enter');
    const dialog = page.getByRole('dialog', { name: 'Rufnamen prüfen' });
    await expect(dialog.getByText('synthetic.001 → synthetic.new')).toBeVisible();
    await expect(async () => { const box = await dialog.boundingBox(); expect(box!.x).toBeGreaterThanOrEqual(0); expect(box!.x + box!.width).toBeLessThanOrEqual(360); }).toPass();
    expect(identifier).toBe('synthetic.001');
    await page.screenshot({ path: `${SHOTS}/phone-identity-dialog.png` });
    await page.keyboard.press('Escape');
    await expect(dialog).toHaveCount(0);
    await expect(check).toBeFocused();
    expect(identifier).toBe('synthetic.001');

    await check.press('Enter');
    await dialog.getByRole('button', { name: 'Jetzt ändern' }).click();
    await expect(dialog).toHaveCount(0);
    await expect(page.getByText('Gilt jetzt')).toBeVisible();
    await expect(page.getByRole('main').getByText(/^synthetic\.001\s*Funktioniert weiter$/)).toBeVisible();
    expect(identifier).toBe('synthetic.new');
    await field.fill('synthetic.new');
    await expect(page.getByText(/Das ist schon die jetzige Kennung/)).toBeVisible();
    proposed = '';
    await check.click();
    await expect(dialog).toHaveCount(0);
    expect(proposed).toBe('');
    await field.clear();
    await page.goBack();
    await expect(page.locator('main code')).toHaveText('synthetic.001');
  });
});

test.describe('desktop 1280px', () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test('light and dark mode follow the setting, persist and keep the contrast of the focus ring', async ({ page }) => {
    await synthetic(page);
    await page.goto('/#/settings/appearance');
    // #323: light and dark are push buttons on the new page „Aussehen“, no radio buttons.
    for (const [label, mode] of [['Hell', 'light'], ['Dunkel', 'dark']] as const) {
      await page.getByRole('button', { name: label, exact: true }).click();
      await expect(page.getByRole('button', { name: label, exact: true })).toHaveAttribute('aria-pressed', 'true');
      await expect(page.locator('html')).toHaveAttribute('data-mode', mode);
      await page.screenshot({ path: `${SHOTS}/desktop-appearance-${mode}.png` });
    }
    await page.reload();
    await expect(page.locator('html')).toHaveAttribute('data-mode', 'dark');
    await page.goto('/#/day-phase');
    await page.screenshot({ path: `${SHOTS}/desktop-day-dark.png` });
  });

  test('Zurück focuses the opener again and the expert area leads back to its overview', async ({ page }) => {
    await synthetic(page);
    await page.goto('/#/settings/expert');
    // #323: the whole row of the expert area is the link.
    const opener = page.getByRole('link', { name: /^Protokoll/ });
    await opener.focus();
    await opener.press('Enter');
    // #323: as in the approved picture, the way back is named after the page it leads to.
    await expect(page.getByRole('main').getByRole('link', { name: 'Expertenbereich', exact: true })).toHaveAttribute('href', '#/settings/expert');
    await page.goBack();
    await expect(opener).toBeFocused();
  });

  test('comparison of two identical states says that everything stays as it was', async ({ page }) => {
    await synthetic(page);
    // #323: the list with free choice of two states moved behind „Alle Einstellungen“.
    await page.goto('/#/changes/all/versions');
    await page.getByRole('checkbox', { name: /zum Vergleich wählen/ }).first().check();
    await page.getByRole('checkbox', { name: /zum Vergleich wählen/ }).nth(1).check();
    await page.getByRole('button', { name: /vergleichen/i }).first().click();
    await expect(page.getByText('Alles bleibt wie bisher')).toBeVisible();
    await page.screenshot({ path: `${SHOTS}/desktop-compare-same.png` });
  });
});

for (const width of [360, 768, 1280]) {
  test(`plugin identifiers at ${width}px in the embedded workbench`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    const id = 'lamp.' + 'x'.repeat(123);
    await synthetic(page, id);
    await page.route('**/plugin-frame.html', route => route.fulfill({
      contentType: 'text/html',
      body: '<!doctype html><body style="margin:0"><iframe src="/#/sources/devices?source_id=source.test" style="border:0;width:100vw;height:100vh"></iframe>',
    }));
    await page.goto('/plugin-frame.html');
    const view = page.frameLocator('iframe');
    const fits = async () => {
      await expect(view.getByText(id, { exact: true })).toBeVisible();
      for (const selector of ['html', 'main']) {
        expect(await view.locator(selector).evaluate(node => node.scrollWidth - node.clientWidth)).toBeLessThanOrEqual(0);
      }
    };
    await expect(view.getByText('Kennung für Plugins', { exact: true })).toHaveCount(2);
    await expect(view.getByText('synthetic.002', { exact: true })).toBeVisible();
    await expect(view.getByText('synthetic.003', { exact: true })).toHaveCount(0);
    await fits();
    await view.locator('body').evaluate(() => {
      Object.defineProperty(navigator, 'clipboard', { value: undefined });
      const execute = document.execCommand.bind(document);
      document.execCommand = command => {
        if (command === 'copy') document.body.dataset.copied = window.getSelection()?.toString();
        return execute(command);
      };
    });
    await view.getByRole('button', { name: 'Kopieren' }).first().click();
    await expect(view.locator('body')).toHaveAttribute('data-copied', id);
    await expect(view.getByText('Kopiert.', { exact: true })).toBeVisible();
    await view.locator(`a[href$="/contracts/view/${id}"]`).click();
    await expect(view.getByText('Kennung für Plugins', { exact: true })).toHaveCount(1);
    await fits();
    await view.locator('body').evaluate(() => { document.execCommand = () => false; });
    await view.getByRole('button', { name: 'Kopieren' }).click();
    await expect(view.getByText(/Markiere die Kennung/)).toBeVisible();
    expect(await view.locator('body').evaluate(() => window.getSelection()?.toString())).toBe(id);
    await page.goto('/#/contracts/list/all');
    await page.getByLabel('Zum Beispiel Fenster').fill('LAMP.XXX');
    await expect(page.getByRole('link').filter({ hasText: id })).toHaveAttribute('href', `#/contracts/view/${id}`);
  });
}
