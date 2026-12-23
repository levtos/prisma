import type { Page } from '@playwright/test';
import type { Scenario } from '../household';
import type { View } from './view';

type Json = Record<string, unknown>;
const KINDS: Record<string, string> = { 'sensor.window.kitchen': 'contact', 'sensor.window.bedroom': 'contact', 'sensor.window.bath': 'contact', 'sensor.door.flat': 'contact', 'sensor.bath.temperature': 'temperature' };
const HAND = 'room.wish.temperature';

/** Kinds are confirmed except one, and one temperature is entered by hand, as in the approved pictures. */
const SENSOR_KINDS = [{ sensor_kind: 'contact', display_name: 'Kontakt' }, { sensor_kind: 'door', display_name: 'Tür' }, { sensor_kind: 'temperature', display_name: 'Temperatur' }, { sensor_kind: 'presence', display_name: 'Aufenthalt' }];
const RULE = { mode: 'periodic_ttl', interval_s: 900 };

export const sourceScenario: Scenario = {
  api: name => name === 'registry/freshness/proposals' ? { sensor_kinds: SENSOR_KINDS, proposals: { 'phone.mika': { sensor_kind: 'presence' } } }
    : name === 'registry/freshness' ? { identical_own_rules: [{ sensor_kind: 'temperature', rule: RULE, sources: { 'sensor.bath.temperature': {}, [HAND]: {} } }] }
    : undefined,
  config: config => {
    for (const row of config.sources) { const kind = KINDS[row.source_id as string]; if (kind) Object.assign(row, { sensor_kind: kind, sensor_kind_origin: 'confirmed' }); }
    config.sources.push({ source_id: HAND, display_name: 'Von Hand eingetragen', origin: 'manual', manual_allow_future: true, value_schema: { type: 'number', required: true, unit: '°C' }, freshness: { mode: 'event_stateful' }, freshness_selection: { kind: 'own' } } as Json);
    config.contracts.push({ contract_id: 'climate.wish', display_name: 'Wunschtemperatur', type_id: 'climate.room_temperature', type_version: 1, enabled: true, inputs: [{ name: 'temperature', ref: HAND }], parameters: {} });
    // A source with its own time carries that time in its selection.
    for (const row of config.sources) if ((row.freshness_selection as Json | undefined)?.kind === 'own') row.freshness_selection = { kind: 'own', rule: row.freshness };
    (config.contracts.find(row => row.contract_id === 'opening.kitchen') as Json).refresh_plan = { trigger_ref: 'presence.household.value', targets: ['sensor.window.kitchen'], attempt_offsets_s: [0, 10, 30], window_s: 60, cooldown_s: 600 };
  },
};

const kitchen = encodeURIComponent('sensor.window.kitchen');
const click = (name: string | RegExp, role: 'button' | 'link' = 'button') => (page: Page) => page.getByRole(role, { name }).first().click();
const view = (key: string, path: string, sees: string | RegExp, more: Partial<View> = {}): View => ({ key, path, sees, scenario: sourceScenario, ...more });

export const sourceViews: View[] = [
  view('quellen', '/sources/devices', 'Woher kommen die Antworten?', { light: true }),
  view('quelle', `/sources/devices?source_id=${kitchen}`, 'Was möchtest du ändern?', { light: true }),
  view('hinzu', '/sources/devices', 'Quelle hinzufügen', { act: click('Hinzufügen') }),
  view('geraet', '/sources/devices', 'Gerät aus Home Assistant hinzufügen', { act: async page => { await click('Hinzufügen')(page); await page.getByRole('dialog').getByRole('button').nth(1).click(); } }),
  view('angabe', `/sources/manual/${HAND}`, 'Von Hand eintragen'),
  view('dauerhaft', `/sources/manual/${HAND}`, /dauerhaft|bis du/i, { act: click('Bis ich die Angabe ändere') }),
  view('verknuepfung', `/sources/link/${kitchen}`, 'Fenster in der Küche'),
  view('abhaengig', `/sources/needs/${kitchen}`, 'Fenster in der Küche'),
  view('pflege', `/sources/edit/${kitchen}`, 'Fenster in der Küche'),
  view('umziehen', `/sources/move/${kitchen}`, 'Fenster in der Küche'),
  view('aktualitaet', '/sources/freshness', 'Kontakte', { light: true }),
  view('typ', '/sources/freshness/kind', /Art/),
  view('frist-regel', '/sources/freshness/rule/freshness.contacts', 'Erneut nachfragen'),
  view('einzeln', `/sources/freshness/source/${kitchen}`, 'Erneut nachfragen'),
  view('buendeln', '/sources/freshness/share', /Frist/),
];
