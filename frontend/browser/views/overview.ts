import type { Page } from '@playwright/test';
import { envelope, make } from '../household';
import type { View } from './view';

/** Several areas hide behind "Mehr" only on a phone; wider screens show all tabs. */
const more = async (page: Page) => { if (page.viewportSize()!.width < 768) await page.getByRole('button', { name: 'Mehr' }).click(); };
const menu = async (page: Page) => { if (page.viewportSize()!.width <= 900) await page.getByRole('button', { name: 'Menü' }).click(); };
const lost = (code: string, id: string) => make(null, { status: 'unknown', quality: 'degraded', reasons: [{ code, input: id, source_id: id, since: '2027-12-20T21:10:00+01:00' }] });

export const overviewViews: View[] = [
  { key: 'uebersicht', path: '/', sees: 'Eine Sache braucht dich', light: true },
  { key: 'grund', path: '/', sees: 'Warum fehlt der Weckplan?', act: page => page.getByRole('button', { name: 'Warum?' }).click() },
  { key: 'ereignisse', path: '/events', sees: 'Das Fenster in der Küche ist offen.' },
  { key: 'anordnung', path: '/arrange', sees: 'Was möchtest du zuerst sehen?' },
  { key: 'menue', path: '/', sees: 'Eine Sache braucht dich', act: menu },
  { key: 'mehr', path: '/', sees: 'Eine Sache braucht dich', act: more },
  { key: 'quelle-wahl', path: '/attention', sees: 'Zwei Kalender brauchen deine Hilfe.', scenario: {
    config: config => { config.sources.push({ source_id: 'calendar.free', display_name: 'Feiertage', value_schema: { type: 'json', required: true }, freshness: { maximum_age_seconds: 900 } }); config.bindings.push({ binding_id: 'calendar.free.binding', source_id: 'calendar.free', display_name: 'Feiertage', adapter: { kind: 'ha_calendar', ha_entity_id: 'calendar.free', window: { past_days: 1, future_days: 14 }, max_age_s: 3600 } }); (config.contracts.find(row => row.contract_id === 'day.kind')!.inputs as unknown[]).push({ name: 'holidays', ref: 'calendar.free' }); },
    live: live => { live['day.kind'] = envelope('day.kind', 'day.context_at', 4, { value: lost('input_stale', 'calendar.main'), workday: lost('calendar_coverage_missing', 'calendar.free') }); },
  } },
  { key: 'leer', path: '/', sees: 'Willkommen bei Prisma', scenario: { config: config => { config.contracts.length = 0; }, live: live => { for (const id of Object.keys(live)) delete live[id]; } } },
  { key: 'laedt', path: '/', sees: 'Verbindung wird geprüft', scenario: { dropped: true } },
  { key: 'offline', path: '/', sees: 'Keine Verbindung', scenario: { dropped: true } },
];
