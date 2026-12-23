import type { Page } from '@playwright/test';
import type { Scenario } from '../household';
import type { View } from './view';

type Json = Record<string, unknown>;
const KINDS: Record<string, string> = { 'sensor.window.kitchen': 'contact', 'sensor.window.bedroom': 'contact', 'sensor.window.bath': 'contact', 'sensor.door.flat': 'contact', 'sensor.bath.temperature': 'temperature' };
const HAND = 'room.wish.temperature';

/** Kinds are confirmed except one, and one temperature is entered by hand, as in the approved pictures. */
const SENSOR_KINDS = [{ sensor_kind: 'contact', display_name: 'Kontakt' }, { sensor_kind: 'door', display_name: 'Tür' }, { sensor_kind: 'temperature', display_name: 'Temperatur' }, { sensor_kind: 'presence', display_name: 'Aufenthalt' }];
const RULE = { mode: 'periodic_ttl', interval_s: 900 };
const PLACES: Record<string, string> = { 'sensor.window.kitchen': 'Küche', 'sensor.window.bedroom': 'Schlafzimmer', 'sensor.window.bath': 'Bad', 'sensor.bath.temperature': 'Bad' };
const VALUES: Record<string, string | number> = { 'sensor.window.kitchen': 'open', 'sensor.window.bedroom': 'closed', 'sensor.window.bath': 'closed', 'sensor.door.flat': 'closed', 'sensor.bath.temperature': 21.3, 'phone.mika': 'home', [HAND]: 21 };
const NAMES: Record<string, string> = { 'sensor.window.kitchen': 'Fenster Küche', 'sensor.window.bedroom': 'Fenster Schlafzimmer', 'sensor.window.bath': 'Fenster Bad', 'sensor.door.flat': 'Wohnungstür', 'sensor.bath.temperature': 'Thermometer Bad', 'phone.mika': 'Telefon von Mika' };
const at = (clock: string) => `2027-12-21T${clock}:00+01:00`;
const REPORTS = Object.entries(VALUES).map(([source_id, value]) => ({ source_id, value, forecast_points: 0, availability: 'available', problem: null, received_at: at('08:22'), measured_at: at('08:22'), valid_until: at(source_id === HAND ? '18:00' : '08:37') }));
const ENTITIES = Object.keys(VALUES).filter(id => id !== HAND).map(id => ({ entity_id: `sensor.${id.replaceAll('.', '_')}`, display_name: NAMES[id], device_class: id.includes('window') ? 'window' : id.includes('door') ? 'door' : id.includes('temperature') ? 'temperature' : null, state_class: null, unit: id.includes('temperature') ? '°C' : null, attributes: [], area_id: PLACES[id] ?? null, area_name: PLACES[id] ?? null, current_value: String(VALUES[id]) }));

export const sourceScenario: Scenario = {
  api: name => name === 'sources/current' ? REPORTS
    : name === `evidence/${HAND}` ? [{ manual: { request_id: 'manual-1', valid_from: at('08:22'), recorded_at: at('08:22') }, value_raw: VALUES[HAND] }]
    : name === 'ha/entities' ? { items: ENTITIES, areas: [], next_cursor: null }
    : name === 'registry/freshness/proposals' ? { sensor_kinds: SENSOR_KINDS, proposals: { 'phone.mika': { sensor_kind: 'presence' } } }
    : name === 'registry/freshness' ? { identical_own_rules: [{ sensor_kind: 'temperature', rule: RULE, sources: { 'sensor.bath.temperature': {}, [HAND]: {} } }] }
    : undefined,
  config: config => {
    (config.dependencies as Json[]).push({ dependency_id: 'link.flat', kind: 'mqtt', display_name: 'Verbindung zur Wohnung' });
    (config.sources.find(row => row.source_id === 'sensor.window.kitchen') as Json).dependency_id = 'link.flat';
    Object.assign((config.freshness_templates as Json[])[0]!, { sensor_kind: 'contact' });
    for (const row of config.sources) { const kind = KINDS[row.source_id as string]; if (kind) Object.assign(row, { sensor_kind: kind, sensor_kind_origin: 'confirmed' }); }
    config.sources.push({ source_id: HAND, display_name: 'Von Hand eingetragen', origin: 'manual', manual_allow_future: true, value_schema: { type: 'number', required: true, unit: '°C' }, freshness: { mode: 'event_stateful' }, freshness_selection: { kind: 'own' } } as Json);
    config.contracts.push({ contract_id: 'climate.wish', display_name: 'Wunschtemperatur', type_id: 'climate.room_temperature', type_version: 1, enabled: true, inputs: [{ name: 'temperature', ref: HAND }], parameters: {} });
    // The stored form: the selection carries the time, never the old field.
    for (const row of config.sources) {
      if ((row.freshness_selection as Json | undefined)?.kind === 'own') row.freshness_selection = { kind: 'own', rule: row.freshness };
      delete row.freshness;
    }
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
  view('geraet', `/sources/device/${kitchen}`, 'Gerät suchen'),
  view('angabe', `/sources/manual/${HAND}`, 'Von Hand eintragen'),
  view('dauerhaft', `/sources/manual/${HAND}`, /dauerhaft|bis du/i, { act: click('Bis ich die Angabe ändere') }),
  view('zurueck', `/sources/manual/${HAND}`, 'Angabe zurücknehmen?', { act: click('Zurücknehmen') }),
  view('verknuepfung', `/sources/link/${kitchen}`, 'Fenster in der Küche'),
  view('abhaengig', `/sources/needs/${kitchen}`, 'Fenster in der Küche'),
  view('pflege', `/sources/edit/${kitchen}`, 'Fenster in der Küche'),
  view('umziehen', `/sources/move/${kitchen}`, 'Fenster in der Küche'),
  view('trennen', `/sources/link/${kitchen}`, /entfernen\?/, { act: click('Entfernen') }),
  view('aktualitaet', '/sources/freshness', 'Kontakte', { light: true }),
  view('typ', '/sources/freshness/kind', /Art/),
  view('frist-regel', '/sources/freshness/rule/freshness.contacts', 'Erneut nachfragen'),
  view('einzeln', `/sources/freshness/source/${kitchen}`, 'Erneut nachfragen'),
  view('buendeln', '/sources/freshness/share', /Frist/),
];
