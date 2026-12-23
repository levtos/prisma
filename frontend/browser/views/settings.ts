import type { Page } from '@playwright/test';
import type { Scenario } from '../household';
import type { View } from './view';

const at = (clock: string) => `2027-12-21T${clock}+01:00`;
const reports: Scenario = {
  api: name => name === 'history/query/observations' ? { items: [{ id: 'report-1', source_id: 'sensor.window.kitchen', received_at: at('08:21:00') }], next_cursor: null } : undefined,
};
const setup: Scenario = {
  api: name => name === 'setup/status' ? { phase: 'completed', onboarding_complete: true, database_configured: true, installation_id: 'example', csrf_token: 'example' }
    : name === 'setup/bridge' ? { state: 'active' } : undefined,
};
const paused: Scenario = { service: { ha: 'disconnected', publication_confirmed: false, projection_paused: true } };
const kept: Scenario = { config: config => { Object.assign(config, { history_retention: { raw_days: 30, rollup_days: 90, batch_size: 1000, interval_s: 3600 } }); } };

const click = (name: string) => (page: Page) => page.getByRole('button', { name, exact: true }).first().click();
const shorter = (page: Page) => page.getByLabel('Einzelne Messungen · Tage').fill('14');
async function loss(page: Page) { await shorter(page); await click('Verkürzung prüfen')(page); }

export const settingsViews: View[] = [
  { key: 'einstellungen', path: '/settings', sees: 'Für weitere Aufgaben', light: true },
  { key: 'status', path: '/settings/system', sees: 'Offene Aufgaben', light: true },
  { key: 'pause', path: '/settings/system/output', sees: 'Ausgabe pausiert', scenario: paused },
  { key: 'einrichten', path: '/settings/installation', sees: 'Du bist schon verbunden.', scenario: setup },
  { key: 'ablage', path: '/settings/installation/storage', sees: 'Wo liegen deine Angaben?', scenario: setup },
  { key: 'anbindung', path: '/settings/installation/link', sees: 'Die vorhandene Anbindung kann bleiben.', scenario: setup },
  { key: 'ersetzen', path: '/settings/installation/link', sees: 'Jetzt ersetzen', scenario: setup, act: click('Anbindung ersetzen') },
  { key: 'verbindung', path: '/settings/connections', sees: 'Eingehende Meldungen', scenario: reports },
  { key: 'personen', path: '/settings/people', sees: 'So erkennst du den Zustand', light: true },
  { key: 'bild', path: '/settings/people', sees: 'Bild übernehmen', act: click('Bild wählen') },
  { key: 'darstellung', path: '/settings/appearance', sees: 'Weniger Bewegung' },
  { key: 'meldungen', path: '/settings/notifications', sees: 'Erster Hinweis' },
  { key: 'aufbewahrung', path: '/settings/retention', sees: 'Bisher bleiben einzelne Messungen 30 Tage.', scenario: kept, act: shorter },
  { key: 'verlust', path: '/settings/retention', sees: 'Ältere Werte verlieren?', scenario: kept, act: loss },
];
