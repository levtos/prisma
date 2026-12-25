import type { Page } from '@playwright/test';
import type { Scenario } from '../household';
import type { View } from './view';

/** Disk space, the two clean-ups and the values older than 365 days (package 9, #318). Every number is made up. */
type Json = Record<string, unknown>;
const table = (name: string, rows: number, table_bytes: number, index_bytes: number) => ({ name, rows, table_bytes, index_bytes, row_bytes: rows ? Math.round(table_bytes / rows) : null });
const tables = [
  table('contract_state_history', 3_000_000, 4.6e9, 6.1e8), table('cc_pre_b38_contract_state_history', 1_400_000, 2.1e9, 1.2e8), table('source_observation_history', 1_300_000, 1.6e9, 2.2e8),
  table('cc_observation_index', 1_300_000, 6e8, 4.6e8), table('publication', 1_310_000, 2.3e8, 3e7), table('contract_confirmation', 420_000, 9e7, 6e7), table('command_log', 0, 8192, 16_384),
];
const NOW = '2027-12-21T08:23:00+01:00';
const care = (more: Json = {}) => ({ available: true, progress: null, condense: { enabled: false }, duplicates: { state: 'none' }, copies: { state: 'none' }, full_since: '2026-12-21', older_rows: 100_001, ...more });
const ready = {
  duplicates: { state: 'ready', preview: { at: NOW, rows: 3_420_000, remove: 2_610_000, gain_bytes: 4.1e9, needed_bytes: 1.4e9 } },
  copies: { state: 'ready', preview: { at: NOW, rows: 2_800_000, tables: 9, open: {}, gain_bytes: 3.9e9 } },
};
const server = (more: Json = {}): Scenario => ({ api: name => name === 'history/storage' ? { database_bytes: 1.23e10, tables, care: care(more) } : undefined });

const day = (date: string, average: number, low: string, high: string, gaps: [string, string][] = []) => ({ field: 'value', period: date, known_s: 80_000, average, minimum: average - 2.4, minimum_at: `${date}T${low}:00+01:00`, maximum: average + 2.8, maximum_at: `${date}T${high}:00+01:00`, gaps });
const days: Scenario = {
  api: (name, _body, url) => {
    if (!name.startsWith('history/days')) return undefined;
    const by = url?.searchParams.get('by') ?? 'day';
    const items = by === 'year' ? [day('2026-01-01', 21.4, '04:10', '18:20')] : by === 'month' ? [day('2026-01-01', 20.6, '04:10', '18:20'), day('2026-02-01', 21.1, '05:05', '19:45')]
      : [day('2026-02-01', 21.1, '05:05', '19:45'), day('2026-02-02', 20.8, '04:40', '18:05', [['2026-02-02T10:00:00+01:00', '2026-02-02T12:30:00+01:00']])];
    return { by, items, condensed_until: '2026-12-20T23:00:00+00:00' };
  },
};
const click = (name: string) => (page: Page) => page.getByRole('button', { name, exact: true }).first().click();
const DAYS = '/contracts/view/climate.bath.temperature/days';

export const storageViews: View[] = [
  { key: 'speicherplatz', path: '/settings/diagnostics/storage', sees: '12,3 GB', scenario: server(ready), light: true },
  { key: 'speicherplatz-tabellen', path: '/settings/diagnostics/storage', sees: 'cc_pre_b38_contract_state_history', scenario: server(), act: click('Alle Tabellen') },
  { key: 'speicherplatz-frage', path: '/settings/diagnostics/storage', sees: 'Alte Kopien löschen?', scenario: server(ready), act: click('Aufräumen') },
  { key: 'speicherplatz-laeuft', path: '/settings/diagnostics/storage', sees: /Prisma räumt auf: 34 %/, scenario: server({ ...ready, duplicates: { state: 'running' }, progress: { kind: 'duplicates', percent: 34 } }) },
  { key: 'speicherplatz-kuerzen', path: '/settings/diagnostics/storage', sees: 'Älteren Verlauf kürzen?', scenario: server(), act: click('Einschalten') },
  { key: 'weitere-daten', path: '/settings/retention', sees: 'Stände der Antworten', scenario: { api: name => name === 'history/care/limits/preview' ? { rows: 1_310_000 } : undefined }, act: async page => { await page.getByRole('button', { name: /Stände der Antworten/ }).click(); await page.getByRole('dialog').getByLabel('Wie lange bleiben deine Werte?').selectOption('limit'); await page.getByText('Mehr als 100.000 ältere Einträge gehen damit für immer verloren.').waitFor(); } },
  { key: 'tageswerte-monate', path: DAYS, sees: 'Februar 2026', scenario: days, light: true },
  { key: 'tageswerte-tage', path: DAYS, sees: /2 Stunden und 30 Minuten ohne Wert/, scenario: days, act: page => page.getByLabel('Je Zeile').selectOption('day') },
  { key: 'tageswerte-link', path: '/contracts/view/climate.bath.temperature?tab=history', sees: 'Werte vor dem 21.12.2026', scenario: days },
];
