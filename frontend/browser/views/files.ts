import type { Page } from '@playwright/test';
import { household, type Scenario } from '../household';
import type { View } from './view';

const at = (clock: string) => `2027-12-21T${clock}+01:00`;
const RUNNING = '11111111-1111-4111-8111-111111111111';
const UNCLEAR = '22222222-2222-4222-8222-222222222222';
const job = (id: string, path: string, phase: string, created: string, updated = created) => ({ id, path, phase, cancellable: phase === 'running' || phase === 'waiting', created_at: at(created), updated_at: at(updated), error: null, status: null });
const jobs: Scenario = {
  api: name => name === 'system/state' ? { work: { available: true, jobs: [
    job(RUNNING, 'portable/preview', 'running', '08:22:00'),
    job('33333333-3333-4333-8333-333333333333', 'title-sync/apply', 'waiting', '08:18:00'),
    job('44444444-4444-4444-8444-444444444444', 'portable/export', 'finished', '08:02:00', '08:02:12'),
  ] } } : undefined,
};

/** A file that puts the window of the flat into the kitchen. */
const incoming = household();
const reading: Scenario = {
  api: name => {
    if (name === 'editorial') return { items: [{ object: { kind: 'contract', id: 'opening.flat' }, editorial_version: 1, category: 'openings', room: { mode: 'ha', area_id: 'flat', name: 'Wohnung', icon: 'mdi:home', missing: false } }], draft_items: [] };
    if (name === 'portable/preview') return {
      config: incoming, plan_digest: 'example', added: 0, reused: incoming.contracts.length, conflicts: [], unresolved: [],
      editorial_versions: { 'contract:opening.flat': 1 }, editorial_changed: { 'contract:opening.flat': true },
      package: { config: incoming, editorial: [{ object: { kind: 'contract', id: 'opening.flat' }, category: 'openings', room: { name: 'Küche' } }] },
    };
    return undefined;
  },
};

const click = (name: string) => (page: Page) => page.getByRole('button', { name, exact: true }).first().click();
async function choose(page: Page) {
  await page.getByLabel('Datei auswählen').setInputFiles({ name: 'sicherung.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify({ scope: 'config', config: incoming })) });
  await click('Prüfen')(page);
}
/** A save whose answer never arrived: only the browser knows it. */
async function unheard(page: Page) {
  await page.evaluate(id => sessionStorage.setItem(`prisma.save-jobs:${location.pathname}`, JSON.stringify([id])), UNCLEAR);
  await click('Aktualisieren')(page);
}

export const fileViews: View[] = [
  { key: 'dateien', path: '/import-export', sees: 'Was möchtest du sichern?', light: true },
  { key: 'sichern', path: '/import-export', sees: 'Als Datei sichern', act: click('Sicherung prüfen') },
  { key: 'einlesen', path: '/import-export/read', sees: 'Was soll gelten?', scenario: reading, act: choose },
  { key: 'auftraege', path: '/jobs', sees: 'Speichern · Ausgang unklar', scenario: jobs, act: unheard, light: true },
  { key: 'auftrag', path: `/jobs/${RUNNING}`, sees: 'Prüfung abbrechen', scenario: jobs },
  { key: 'stopp', path: `/jobs/${RUNNING}`, sees: 'Prüfung beenden', scenario: jobs, act: click('Prüfung abbrechen') },
];
