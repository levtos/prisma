import type { Page } from '@playwright/test';
import { envelope, make, type Scenario } from '../household';
import type { View } from './view';

const twoPeople: Scenario = {
  config: config => { config.contracts.push(...['location', 'state'].map(kind => ({ ...config.contracts.find(row => row.contract_id === `${kind === 'location' ? 'presence' : 'sleep'}.mika.${kind}`)!, contract_id: `${kind === 'location' ? 'presence' : 'sleep'}.mila.${kind}`, display_name: kind === 'location' ? 'Aufenthalt von Mila' : 'Schlaf von Mila' }))); },
  live: live => { live['presence.mila.location'] = envelope('presence.mila.location', 'presence.location', 1, { value: make('home') }); live['sleep.mila.state'] = envelope('sleep.mila.state', 'sleep.state_view', 2, { value: make('sleep') }); },
};
const weights = async (page: Page, phase: string, value: string) => page.getByRole('textbox', { name: `Teile für ${phase}` }).fill(value);
export const dayViews: View[] = [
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
