import type { Page } from '@playwright/test';
import type { Scenario } from '../household';
import type { View } from './view';

const at = (clock: string, day = '21') => `2027-12-${day}T${clock}+01:00`;

/** An own template beside the shipped ones. */
const own: Scenario = {
  config: config => { (config.definitions as unknown[]).push({ type_id: 'vertrag.tagesphase_24', type_version: 1, display_name: 'Tagesphase mit 24 Abschnitten', schema: { fields: { value: { type: 'bool' } } } }); },
};
/** A running waiting time of the sleep flow. */
const running: Scenario = {
  live: contracts => { contracts['sleep.mika.flow']!.state_machine = { state: 'pre_sleep', since_at: at('08:00:00'), deadline: { at: at('08:35:00'), fired: false } }; },
};
const restartable: Scenario = {
  live: running.live,
  api: name => name.startsWith('manual-restarts/preview/') ? { contract_id: 'sleep.mika.flow', allowed: true, reason: '', initial: 'awake', current_state: 'awake', previous_episode: null, registry_revision: 12, state_token: 'example', direct_contracts: ['wake.mika.plan'], indirect_contracts: [], external_automations_known: false, server_time: at('08:23:00') } : undefined,
};
const protocol: Scenario = {
  api: name => name === 'history/query/diagnostics' ? { items: [
    { id: 'log-1', at: at('08:20:00'), operation: 'token_rotation_requested', rotation_id: 'open' },
    { id: 'log-2', at: at('08:05:00'), operation: 'token_rotated', rotation_id: 'done', actor: { role: 'admin', kind: 'human' } },
    { id: 'log-3', at: at('19:40:00', '20'), operation: 'token_rotated', rotation_id: 'older' },
  ], next_cursor: null } : undefined,
};

const CATALOG = { catalog_id: 'example.titles', version: 1, display_name: 'Beispielgruppe Blau', classification_schema: { values: ['ruhig', 'lebhaft'] } };
const cleanupRow = { identity: 'example-1', key: 'Wolkengarten', kind: 'unclear', protected: false, first_seen: at('07:00:00', '01'), seen_count: 2, source: 'example' };
const catalogs: Scenario = {
  api: (name, body) => {
    if (name === 'catalogs') return [CATALOG];
    if (name !== 'catalogs/cleanup/preview') return undefined;
    const selected = (body?.select_filtered ? ['example-1'] : body?.selected ?? []) as string[];
    return { plan_id: 'example', plan_digest: 'example', items: [cleanupRow], counts: { unclear: 1 }, total: 1, filtered: 1, selected, reset_counters: body?.reset_counters ?? true, next_offset: null, counters_before: 2, catalog_count: 1, sources: ['example'] };
  },
};

const SETTINGS = [
  { key: 'load_interactive_wait_s', name: 'Wartezeit', explanation: 'So lange wartet eine Anfrage, wenn Prisma viel zu tun hat.', value: 15, default: 10, active_value: 10, minimum: 1, maximum: 60, integer: true, unit: 'Sekunden', restart_required: true, pending_restart: true },
];
const operating: Scenario = { api: name => name === 'operations/settings' ? { notice: null, settings: SETTINGS } : undefined };

const click = (name: string) => (page: Page) => page.getByRole('button', { name, exact: true }).first().click();
async function remove(page: Page) {
  await click('Bereinigung prüfen')(page);
  await page.getByRole('checkbox', { name: /Wolkengarten/ }).check();
  await click('Prüfen')(page);
  await click('Aufräumen')(page);
}
async function empty(page: Page) {
  await click('Bereich leeren')(page);
  await click('Aufräumen')(page);
}
async function shorterWait(page: Page) {
  await page.getByLabel('Wert in Sekunden').fill('10');
  await click('Prüfen')(page);
}

export const expertViews: View[] = [
  { key: 'experten', path: '/settings/expert', sees: 'Antworten verstehen', light: true },
  { key: 'vorlagen', path: '/templates/own', sees: 'Vorlage anlegen', scenario: own, light: true },
  { key: 'vorlage', path: '/templates/details/opening_zone.facts/1', sees: 'Wird benutzt für' },
  { key: 'ablauf', path: '/templates/details/sleep.flow/3/flow', sees: 'Übergang' },
  { key: 'zusammenhang', path: '/contracts/relations/graph?start=contract%3Aclimate.heating', sees: 'Liefert die Meldung.', light: true },
  { key: 'diagnose', path: '/settings/diagnostics?contract=wake.mika.plan', sees: 'Nachweis ansehen', light: true },
  { key: 'nachweis', path: '/settings/diagnostics/evidence?contract=sleep.mika.state&hours=720', sees: /Seit / },
  { key: 'eingriff', path: '/settings/diagnostics?contract=sleep.mika.flow', sees: 'Warum startest du den Ablauf neu?', scenario: restartable, act: page => page.getByRole('button', { name: /neu starten/i }).first().click() },
  { key: 'wiederanlauf', path: '/settings/diagnostics/restart?contract=sleep.mika.flow', sees: /Noch 12 Minuten/, scenario: running },
  { key: 'protokoll', path: '/settings/log', sees: /Ausgang ungeklärt/, scenario: protocol, light: true },
  { key: 'uebertragen', path: '/catalog-care/title-sync', sees: 'Auswahl prüfen', scenario: catalogs },
  { key: 'katalogpflege', path: '/catalog-care', sees: 'Bereinigung prüfen', scenario: catalogs, light: true },
  { key: 'bereinigen', path: '/catalog-care', sees: 'Eintrag entfernen?', scenario: catalogs, act: remove },
  { key: 'leeren', path: '/catalog-care', sees: 'Bereich leeren?', scenario: catalogs, act: empty },
  { key: 'betrieb', path: '/settings/operations', sees: 'Diese Vorgabe', scenario: operating, light: true },
  { key: 'neustart', path: '/settings/operations', sees: 'Jetzt speichern', scenario: operating, act: shorterWait },
];
