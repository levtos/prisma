import type { Page } from '@playwright/test';
import { household, type Scenario } from '../household';
import type { View } from './view';

const WINDOWS = '/contracts/view/opening.flat?tab=config';
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true }).click();
const rename = async (page: Page) => { await page.getByLabel('Wie soll der Vertrag heißen?').fill('Alle Fenster'); await button(page, 'Prüfen'); };
const save = async (page: Page) => { await rename(page); await button(page, 'Jetzt speichern'); };
/** The save of one contract answers with this status, everything else as usual. */
const answers = (status: number | object): Scenario => ({ api: name => /^registry\/objects\/contract\/[^/]+\/save$/.test(name) ? status : undefined });
const NOBODY = { added: [], removed: [], changed: [], affected_contracts: ['opening.flat'], possibly_invalidated_contexts: [], objects: {} };
/** A save of several objects at once that has not finished yet. */
const waiting: Scenario = { api: name => name === 'registry/batch/preview' ? { preview_id: 'example', diff: NOBODY, retention_shortening: [], catalog_entries: 0, field_changes: [{ object_id: 'freshness.contacts', fields: [{ field: 'rule', before: { mode: 'periodic_ttl', interval_s: 900 }, after: { mode: 'periodic_ttl', interval_s: 1200 } }] }] } : name === 'registry/batch/save' ? new Promise(() => {}) : undefined };
const DRAFT = { draft_id: 'draft.example', draft_version: 1, display_name: 'Entwurf', base_revision: 12, lifecycle: 'open', base_status: 'known', base_current: true, created_at: '2027-12-21T08:00:00+01:00', updated_at: '2027-12-21T08:00:00+01:00' };
/** An older server without row storage: the contract exists only in the open draft. */
const draft: Scenario = { api: name => {
  if (name === 'info') return { version: '1.3.0', object_storage: false, installation_id: 'example', installation_label: 'Beispiel', epoch_id: 'example-epoch', server_time: '2027-12-21T08:23:00+01:00' };
  if (name === 'registry/drafts') return [DRAFT];
  if (name === `registry/drafts/${DRAFT.draft_id}`) { const config = household(); return { ...DRAFT, config: { ...config, contracts: [...config.contracts, { ...config.contracts.find(item => item.contract_id === 'opening.flat')!, contract_id: 'opening.garden', display_name: 'Fenster im Garten' }] } }; }
  return undefined;
} };
const revisions: Scenario = { api: name => name === 'registry/revisions' ? [12, 11].map(revision => ({ revision, checksum: 'example', config: household(), created_at: `2027-12-${revision + 8}T18:00:00+01:00` })) : undefined };
const compareEqual = async (page: Page) => { await page.locator('#main').getByRole('checkbox').nth(1).waitFor(); for (const box of await page.locator('#main').getByRole('checkbox').all()) await box.check(); await page.getByRole('button', { name: /vergleichen \(2\/2\)/ }).click(); };
const newDoor = async (page: Page) => { await page.getByLabel('Öffnungskontakt auswählen').selectOption({ label: 'Kontakt in der Küche' }); await page.getByLabel('Name', { exact: false }).first().fill('Gartentür'); await page.getByLabel('Wartezeit bis „unsicher“', { exact: true }).fill('15'); await button(page, 'Vertrag prüfen'); };

export const savingViews: View[] = [
  { key: 'pruefung', path: WINDOWS, sees: 'Fenster → Alle Fenster', act: rename },
  { key: 'neuer-stand', path: WINDOWS, sees: 'Der Stand hat sich geändert', scenario: answers(409), act: save },
  { key: 'antwort', path: WINDOWS, sees: 'Hat das Speichern geklappt?', scenario: answers(504), act: save },
  { key: 'ergebnis', path: WINDOWS, sees: 'Prisma hat die Änderung bestätigt.', scenario: answers({ object_id: 'opening.flat', row_version: 2, affected_contracts: 0 }), act: save },
  { key: 'gesperrt', path: WINDOWS, sees: 'Du darfst nur nachsehen', scenario: { api: name => name.endsWith('/preview') ? 403 : undefined }, act: rename },
  { key: 'wartend', path: WINDOWS, sees: 'Auftrag ansehen', loading: true, scenario: waiting, act: async page => { await page.getByLabel('Wie lange darf eine Meldung fehlen?').first().fill('20'); await button(page, 'Prüfen'); await button(page, 'Jetzt speichern'); } },
  { key: 'neu-pruefen', path: '/contracts/new/form?type=opening.single_contact%401', sees: 'Neuen Vertrag prüfen', act: newDoor },
  { key: 'unveraendert', path: '/changes/versions', sees: 'Beide Stände sind gleich.', scenario: revisions, act: compareEqual },
  { key: 'entwurf-ohne', path: '/contracts/view/opening.garden', sees: 'Noch nicht aktiv', scenario: draft, act: async page => { await page.evaluate(id => sessionStorage.setItem('terra.workingDraft', id), DRAFT.draft_id); await page.reload(); } },
  { key: 'leer-kalender', path: '/mailbox/calendar', sees: 'Noch kein Kalender', scenario: { config: config => { config.bindings = config.bindings.filter(item => (item.adapter as { kind: string }).kind !== 'ha_calendar'); } } },
  { key: 'quelle-fehlt', path: '/day-phase/edit', sees: 'Die Uhrzeit fehlt', scenario: { api: name => name === 'day-phase/plan' ? { available: false, reason: 'site_missing' } : undefined } },
];
