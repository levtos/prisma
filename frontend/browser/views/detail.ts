import type { Page } from '@playwright/test';
import { contract, envelope, household, make, type Scenario } from '../household';
import type { View } from './view';

type Config = ReturnType<typeof household>;
const at = (id: string, part = '') => `/contracts/view/${id}${part}`;
const WINDOWS = at('opening.flat'); const SLEEP = at('sleep.mika.state');
/** The heating reads the windows, a reminder reads the heating. */
const readers: Scenario = {
  config: config => { config.contracts.push(contract('home.reminder', 'Erinnerung', 'media.tv_usage', 1, [['window', 'opening.flat.any_open'], ['heating', 'climate.heating.value']])); },
  live: live => { live['home.reminder'] = envelope('home.reminder', 'media.tv_usage', 1, { value: make(null, { status: 'not_applicable' }) }); },
};
const LIMITS = { lower_1: 150, upper_1: 200, lower_2: 1000, upper_2: 1200, lower_3: 5000, upper_3: 5500 };
const band = (config: Config) => { config.contracts.push(contract('presence.mika.band', 'Entfernung', 'presence.distance_band', 1, [['distance', 'phone.mika']], { parameters: LIMITS })); };
const distance: Scenario = { config: band, live: live => { live['presence.mika.band'] = envelope('presence.mika.band', 'presence.distance_band', 1, { value: make('near') }); } };
const EVENING = '2027-12-20T22:33:00+01:00'; const evening = (clock: string) => `2027-12-20T${clock}:00+01:00`;
const bedtime: Scenario = { now: EVENING, live: live => { for (const id of ['sleep.mika.flow', 'sleep.mika.state']) live[id] = { ...live[id]!, fields: { ...live[id]!.fields as object, value: make('pre_sleep', { since: evening('22:00') }), since_at: make(evening('22:00')), episode_active: make(true), episode_started_at: make(evening('22:00')), deadline_at: make(evening('22:45')) } }; } };
const row = (name: string) => (page: Page) => page.getByRole('button', { name }).click();
const more = async (page: Page, name: string) => { await page.locator('#main').getByRole('button', { name: /^Mehr\b/ }).click(); await page.getByRole('dialog').getByRole('button', { name, exact: true }).click(); };
const off = (config: Config) => { config.contracts.find(item => item.contract_id === 'opening.flat')!.enabled = false; };

const chain: Scenario = { ...readers, config: config => { readers.config!(config); config.contracts.at(-1)!.inputs = [{ name: 'heating', ref: 'climate.heating.value' }]; } };

export const detailViews: View[] = [
  { key: 'vertrag', path: WINDOWS, sees: 'Warum weiß ich das?', light: true, scenario: readers },
  { key: 'fenstergrund', path: `${WINDOWS}?why=1`, sees: 'Warum ist ein Fenster offen?', scenario: readers },
  { key: 'einzelheiten', path: `${WINDOWS}/details`, sees: 'Wert jetzt' },
  { key: 'einzelheiten-tagesart', path: at('day.kind', '/details'), sees: 'Wert jetzt' },
  { key: 'nutzer', path: `${WINDOWS}/users`, sees: 'Über „Heizung“', scenario: chain },
  { key: 'anwesenheit', path: at('presence.household'), sees: 'Woher weiß ich das?', scenario: distance },
  { key: 'tuer', path: at('opening.door'), sees: 'Woher weiß ich das?' },
  { key: 'waerme', path: at('climate.bath.temperature'), sees: 'Woher weiß ich das?' },
  { key: 'verlauf', path: `${WINDOWS}?tab=history`, sees: 'Gewählter Wechsel', light: true },
  { key: 'wechsel', path: `${WINDOWS}/changes`, sees: 'Wechsel als Liste' },
  { key: 'schlaf', path: SLEEP, sees: 'Du bist wach.' },
  { key: 'schlafverlauf', path: `${SLEEP}?tab=history`, sees: 'Gewählter Wechsel', light: true },
  { key: 'vorschlaf', path: `${SLEEP}/bedtime`, sees: 'Noch 12 Minuten', scenario: bedtime },
  { key: 'frist', path: `${SLEEP}/bedtime`, sees: 'Zeit verlängern?', scenario: bedtime, act: row('Auf 45 Minuten verlängern') },
  { key: 'vertrag-anpassen', path: `${WINDOWS}?tab=config`, sees: 'Wie soll der Vertrag heißen?', light: true },
  { key: 'grenzen', path: `${at('presence.mika.band')}/limits?from=presence.household`, sees: /Die innere Grenze ist größer/, scenario: distance, act: async page => { await page.getByLabel('Innere Grenze in Metern').first().fill('1000'); await page.getByLabel('Äußere Grenze in Metern').first().fill('150'); } },
  { key: 'mehr-vertrag', path: WINDOWS, sees: 'Mehr für „Fenster“', scenario: readers, act: page => page.locator('#main').getByRole('button', { name: /^Mehr\b/ }).click() },
  { key: 'kennung', path: `${WINDOWS}/identity`, sees: 'Fenster in der Wohnung' },
  { key: 'rufname', path: `${WINDOWS}/identity`, sees: 'Fenster → Offene_Fenster', act: async page => { await page.getByLabel('Neuer Rufname').fill('Offene_Fenster'); await page.getByRole('button', { name: 'Folgen prüfen' }).click(); } },
  { key: 'aus', path: WINDOWS, sees: /verlieren|bekommen/, scenario: readers, act: page => more(page, 'Ausschalten') },
  { key: 'entfernen', path: WINDOWS, sees: /verlieren/, scenario: readers, act: page => more(page, 'Entfernen') },
  { key: 'ausgeschaltet', path: WINDOWS, sees: 'Dieser Vertrag ist ausgeschaltet', scenario: { config: off } },
  { key: 'messung', path: at('opening.kitchen'), sees: 'Noch keine Messung', scenario: { live: live => { live['opening.kitchen'] = envelope('opening.kitchen', 'opening.single_contact', 1, { value: make(null, { status: 'unknown', quality: 'degraded', reasons: [{ code: 'input_absent', input: 'contact', source_id: 'sensor.window.kitchen', since: null }] }) }); } } },
  { key: 'feldfehler', path: `${WINDOWS}?tab=config`, sees: 'Dieses Feld kann ich nicht anzeigen', scenario: { config: config => { config.contracts.find(item => item.contract_id === 'opening.flat')!.type_id = 'opening_zone.other'; } } },
  { key: 'letzter', path: WINDOWS, sees: 'Danach gibt es keine Verträge mehr.', scenario: { config: config => { config.contracts.splice(0, config.contracts.length, config.contracts.find(item => item.contract_id === 'opening.flat')!); } }, act: page => more(page, 'Entfernen') },
];
