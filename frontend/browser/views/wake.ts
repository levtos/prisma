import type { Page } from '@playwright/test';
import { contract, envelope, make, TWO_RULES, type Scenario } from '../household';
import type { View } from './view';

const PLAN = '/contracts/view/sleep.mika.state'; const SETTINGS = `${PLAN}?tab=config`;
const twoRules: Scenario = { config: config => { const flow = config.contracts.find(item => item.contract_id === 'sleep.mika.flow')!; const settings = (flow.parameters as { wake_settings: object }).wake_settings; flow.parameters = { wake_settings: { ...settings, rules: TWO_RULES } }; } };
const signs: Scenario = {
  config: config => { config.contracts.push(contract('climate.bath.shower', 'Duschen erkannt', 'climate.shower_active', 1, [['value', 'sensor.bath.temperature']]), contract('opening.stairs', 'Tür geöffnet', 'opening.single_contact', 1, [['contact', 'sensor.door.flat']])); },
  live: live => { live['climate.bath.shower'] = envelope('climate.bath.shower', 'climate.shower_active', 1, { value: make(false) }); live['opening.stairs'] = envelope('opening.stairs', 'opening.single_contact', 1, { value: make('closed') }); },
};
const FILE = { format: 'prisma.sleep.sources.v1', hot_water: 'climate.bath.shower', floor_door: 'opening.stairs' };
const button = (name: string) => (page: Page) => page.getByRole('button', { name, exact: true }).click();
const choose = async (page: Page, content: object) => { await button('Wecksignale importieren')(page); await page.locator('input[type=file]').setInputFiles({ name: 'wecksignale.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(content)) }); };
const connect = async (page: Page) => { await choose(page, FILE); await page.getByRole('heading', { name: 'Wecksignale verbinden' }).waitFor(); };

export const wakeViews: View[] = [
  { key: 'weckplan', path: SETTINGS, sees: 'Nächstes Wecken noch unbekannt', light: true },
  { key: 'regeln', path: `${PLAN}/rules`, sees: 'Deine Regeln' },
  { key: 'regelwechsel', path: `${PLAN}/order`, sees: 'Welche Regel gilt zuerst?', scenario: twoRules },
  { key: 'reihenfolge', path: `${PLAN}/order`, sees: 'Feiertag vor Wochenende → Wochenende vor Feiertag', scenario: twoRules, act: async page => { await button('Regeln tauschen')(page); await button('Reihenfolge prüfen')(page); } },
  { key: 'ausnahme', path: `${PLAN}/day`, sees: 'Was soll gelten?', act: page => page.getByLabel('Wecken um').fill('03:00') },
  { key: 'handzeit', path: `${PLAN}/day`, sees: 'Zeit für morgen prüfen', act: async page => { await page.getByLabel('Wecken um').fill('03:00'); await button('Prüfen')(page); } },
  { key: 'signale', path: SETTINGS, sees: 'Wähle die Datei für deine Dusche und deine Tür.', act: button('Wecksignale importieren') },
  { key: 'falsch', path: SETTINGS, sees: 'Diese Datei passt nicht', act: page => choose(page, { format: 'something.else' }) },
  { key: 'zuordnen', path: SETTINGS, sees: 'Diese Signale passen zu deinem Plan.', scenario: signs, act: connect },
  { key: 'unterschied', path: SETTINGS, sees: 'Dusche → Duschen erkannt', scenario: signs, act: async page => { await connect(page); await button('Prüfen')(page); } },
];
