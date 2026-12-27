import type { Page } from '@playwright/test';
import type { Scenario } from '../household';
import type { View } from './view';

type Json = Record<string, unknown>;
const CATALOG = { catalog_id: 'example.moods', version: 1, display_name: 'Beispielkatalog', unassigned_value: 'calm', classification_schema: { values: ['calm', 'lively'], legend: { calm: { display_name: 'Ruhig', description: '' }, lively: { display_name: 'Lebhaft', description: '' } } } };
const at = (day: number) => `2027-12-${day}T08:00:00+01:00`;
const BASE = { catalog_id: CATALOG.catalog_id, definition_version: 1, scope: 'example', media_type: 'music', signal_type: 'title', note: '', display_name: '', classification: null, master_key: null, complete: true, semantic_digest: 'x', first_seen: at(16) };
const MAIN = { ...BASE, identity: 'garden', key: 'Wolkengarten', effective_classification: 'calm', review_status: 'open', last_seen: at(21), variant_count: 1 };
const SHORT = { ...BASE, identity: 'garden-short', key: 'Wolkengarten kurz', effective_classification: 'calm', review_status: 'reviewed', master_key: 'Wolkengarten', master_identity: 'garden', last_seen: at(19) };
const OTHER = { ...BASE, identity: 'garden-red', key: 'Wolkengarten rot', display_name: 'Wolkengarten', display_metadata: { artist: 'Beispielgruppe Rot' }, effective_classification: 'lively', classification: 'lively', review_status: 'reviewed', last_seen: at(20) };
const ENTRIES = [MAIN, SHORT];

export const catalogScenario: Scenario = {
  api: (name, _body, url) => {
    const query = url.searchParams;
    if (name === 'catalogs') return [CATALOG];
    if (name === 'catalogs/care') return { items: query.get('view') === 'open' ? [MAIN, OTHER] : ENTRIES.filter(row => !query.get('q') || row.key.includes(query.get('q')!)), content_revision: 3, next_cursor: null };
    if (name === 'catalogs/entry') { const row = ENTRIES.find(item => item.identity === query.get('identity')) ?? MAIN; return { content_revision: 3, active_revision: 7, entry: row, effective_classification: row.effective_classification, complete: true }; }
    if (name === 'catalogs/entries') return { items: [{ ...MAIN, display_metadata: { artist: 'Beispielgruppe Blau' } }, OTHER], content_revision: 3, next_cursor: null };
    if (name === 'catalogs/care/preview') return { affected_keys: 2, affected_contracts: 1, changes: [] };
    if (name === 'catalogs/history') return [
      { revision: 3, head_revision: 3, active_revision: 7, at: at(21), reason: '', affected: ['garden', 'garden-short'] },
      { revision: 2, head_revision: 3, active_revision: 7, at: at(18), reason: '', affected: ['garden'] },
    ];
    return undefined;
  },
  config: config => {
    (config as unknown as Json).catalogs = [
      { catalog_id: 'mood', version: 1, kind: 'map', display_name: 'Stimmung', entries: { calm: 'Ruhig', lively: 'Lebhaft' } },
      { ...CATALOG, kind: 'managed', identity_rule: { version: 1, fields: ['scope', 'media_type', 'signal_type', 'normalized_key'], normalizer: 'normalize_key' }, master_depth: 1 },
    ];
  },
};

const click = (name: string) => (page: Page) => page.getByRole('button', { name }).click();
const mark = async (page: Page) => {
  await page.getByRole('checkbox', { name: 'Wolkengarten', exact: true }).check();
  await page.getByRole('checkbox', { name: 'Wolkengarten kurz' }).check();
  await page.getByRole('combobox').selectOption('lively');
};
const bulk = async (page: Page) => {
  await mark(page);
  await click('2 Einträge prüfen')(page);
};
const view = (key: string, path: string, sees: string | RegExp, more: Partial<View> = {}): View => ({ key, path, sees, scenario: catalogScenario, ...more });

export const catalogViews: View[] = [
  view('katalog', '/catalog-care/titles', 'Beispielkatalog', { light: true }),
  view('eintrag', '/catalog-care/titles/entry?identity=garden', 'Das ist die Vorgabe im Katalog.'),
  view('variante', '/catalog-care/titles/master?identity=garden-short', 'Haupteintrag wählen'),
  view('gruppe', '/catalog-care/titles/group', 'Gemeinsam ändern', { act: mark }),
  view('beispiel-auswahl', '/catalog-care/titles/group', 'Wer nutzt die Klasse?', { act: bulk }),
  view('werte', '/catalog-care/titles/lists', 'Wertelisten'),
  view('klassen', '/catalog-care/titles/classes', 'Klassen verwalten'),
  view('katalogstand', '/catalog-care/titles/history', 'Wähle zuerst einen Stand.'),
];
