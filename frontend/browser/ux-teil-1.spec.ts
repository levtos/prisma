import { expect, test, type Page } from '@playwright/test';
import { SIZES, noSideways, picture } from './acceptance';
import { envelope, make, openHousehold, type Scenario } from './household';

/**
 * The views of UX part 1 (#322) against the approved pictures: every view opens
 * at 360, 768 and 1280 px with an invented household and never scrolls sideways.
 */
interface View { key: string; path: string; sees: string | RegExp; scenario?: Scenario; act?: (page: Page) => Promise<unknown>; light?: boolean; loading?: boolean }
const twoPeople: Scenario = {
  config: config => { config.contracts.push(...['location', 'state'].map(kind => ({ ...config.contracts.find(row => row.contract_id === `${kind === 'location' ? 'presence' : 'sleep'}.mika.${kind}`)!, contract_id: `${kind === 'location' ? 'presence' : 'sleep'}.mila.${kind}`, display_name: kind === 'location' ? 'Aufenthalt von Mila' : 'Schlaf von Mila' }))); },
  live: live => { live['presence.mila.location'] = envelope('presence.mila.location', 'presence.location', 1, { value: make('home') }); live['sleep.mila.state'] = envelope('sleep.mila.state', 'sleep.state_view', 2, { value: make('sleep') }); },
};
const weights = async (page: Page, phase: string, value: string) => page.getByRole('textbox', { name: `Teile für ${phase}` }).fill(value);
const views: View[] = [
  { key: 'tagesphase', path: '/day-phase?phase=5', sees: 'Welche Tageszeit ist gerade?', light: true },
  { key: 'phasen', path: '/day-phase/phases', sees: 'Alle 12 Phasen' },
  { key: 'sonne', path: '/day-phase', sees: 'Warum diese Zeiten?', act: page => page.getByRole('button', { name: 'Warum?' }).click() },
  { key: 'datum', path: '/day-phase/date?date=2027-12-21', sees: 'Anderen Tag ansehen' },
  { key: 'zeiten', path: '/day-phase/edit', sees: 'So sähe der 21. Dezember aus', light: true },
  { key: 'standard', path: '/day-phase/edit', sees: 'Alle Zeiten zurücksetzen?', act: page => page.getByRole('button', { name: 'Standard wiederherstellen' }).click() },
  { key: 'jahr', path: '/day-phase/year', sees: '365 Tage im Blick', light: true },
  { key: 'viele', path: '/day-phase/people', sees: 'Mila schläft', scenario: twoPeople },
  { key: 'unbekannt', path: '/day-phase', sees: 'Die Sonnenzeiten fehlen', scenario: { live: live => { live['day.phase'] = envelope('day.phase', 'day.phase', 2, { value: make(null, { status: 'unknown', quality: 'degraded' }) }); } } },
  { key: 'jahrdiff', path: '/day-phase/edit', sees: 'Was ändert sich im Jahr?', act: async page => { await weights(page, 'Vormittag', '196'); await page.getByRole('button', { name: 'Jahr prüfen' }).click(); await page.getByRole('button', { name: 'Änderung ansehen' }).click(); } },
  { key: 'kurz', path: '/day-phase/edit', sees: 'Eine Phase ist zu kurz', act: async page => { await page.getByRole('button', { name: 'Übergang' }).click(); await weights(page, 'Morgen', '0,2'); await page.getByRole('button', { name: 'Jahr prüfen' }).click(); } },
];

for (const mode of ['dark', 'light'] as const) for (const size of SIZES) test.describe(`${mode} ${size.width}px`, () => {
  test.use({ viewport: size, colorScheme: mode });
  for (const view of views.filter(item => mode === 'dark' || item.light)) test(view.key, async ({ page }) => {
    await openHousehold(page, view.scenario);
    await page.goto(`/#${view.path}`);
    await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible();
    await view.act?.(page);
    await expect(page.getByText(view.sees).first()).toBeVisible({ timeout: 15_000 });
    await page.waitForLoadState('networkidle');
    if (!view.loading) await expect(page.getByText('Lädt …')).toHaveCount(0, { timeout: 15_000 });
    await noSideways(page, view.key);
    await picture(page, view.key, size.width, mode);
  });
});
