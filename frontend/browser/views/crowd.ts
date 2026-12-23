import { contract, envelope, household, make, type Scenario } from '../household';
import type { View } from './view';

/**
 * An invented household with about a hundred contracts (#323, part C): many media,
 * device and climate answers. The pictures show whether lists, search and filters stay clear.
 */
type Json = Record<string, unknown>;
const ROOMS = ['Wohnzimmer', 'Küche', 'Schlafzimmer', 'Bad', 'Flur', 'Arbeitszimmer', 'Gästezimmer', 'Kinderzimmer', 'Esszimmer', 'Keller', 'Dachboden', 'Werkstatt', 'Waschküche', 'Speisekammer', 'Wintergarten'];
/** How people name things in these rooms: "im Bad", "in der Küche". */
const AT: Record<string, string> = { Küche: 'in der', Werkstatt: 'in der', Waschküche: 'in der', Speisekammer: 'in der', Dachboden: 'auf dem' };
const named = (thing: string, place: string) => `${thing} ${AT[place] ?? 'im'} ${place}`;
const MEDIA = ['tv', 'streaming', 'gaming', 'other'];

interface Kind { key: string; name: string; type: string; version: number; category: string; value: (room: number) => unknown }
const KINDS: Kind[] = [
  { key: 'media', name: 'Fernseher', type: 'media.tv_usage', version: 1, category: 'media', value: room => MEDIA[room % MEDIA.length] },
  { key: 'light', name: 'Licht', type: 'ha.manual_change', version: 1, category: 'devices', value: room => room % 3 === 0 },
  { key: 'blind', name: 'Rollladen', type: 'ha.manual_change', version: 1, category: 'devices', value: room => room % 4 === 0 },
  { key: 'plug', name: 'Steckdose', type: 'ha.manual_change', version: 1, category: 'devices', value: () => false },
  { key: 'temperature', name: 'Temperatur', type: 'climate.room_temperature', version: 1, category: 'climate', value: room => 17 + room % 6 + 0.4 },
  { key: 'window', name: 'Fenster', type: 'opening.single_contact', version: 1, category: 'openings', value: room => room % 7 === 0 ? 'open' : 'closed' },
];

const id = (kind: Kind, room: number) => `crowd.${kind.key}.${room}`;
const each = <T,>(build: (kind: Kind, room: number, place: string) => T) => ROOMS.flatMap((place, room) => KINDS.map(kind => build(kind, room, place)));

function config(registry: ReturnType<typeof household>) {
  registry.contracts.push(...each((kind, room, place) => contract(id(kind, room), named(kind.name, place), kind.type, kind.version)));
}

/** One room in five has a climate sensor that stopped answering, so some rows need a look. */
function live(contracts: Record<string, Json>) {
  for (const item of each((kind, room) => {
    const silent = kind.key === 'temperature' && room % 5 === 4;
    const value = silent
      ? make(null, { status: 'unknown', quality: 'degraded', reasons: [{ code: 'input_stale', input: 'sensor.bath.temperature' }] })
      : make(kind.value(room), { since: '2027-12-21T07:00:00+01:00' });
    return envelope(id(kind, room), kind.type, kind.version, { value });
  })) contracts[item.contract_id as string] = item;
}

/** Rooms and groups come from the editorial record, as they do in the app. */
function api(name: string) {
  if (name !== 'editorial') return undefined;
  const rows = each((kind, room, place) => ({ object: { kind: 'contract', id: id(kind, room) }, editorial_version: 1, category: kind.category, room: { mode: 'ha', area_id: `room-${room}`, name: place, icon: 'mdi:home', missing: false } }));
  return { items: rows, draft_items: [] };
}

const crowd: Scenario = { config, live, api };
export const CROWD_SIZE = ROOMS.length * KINDS.length;
export const crowdScenario = crowd;

export const crowdViews: View[] = [
  { key: 'gross-uebersicht', path: '/', sees: /Uhr/, scenario: crowd, light: true },
  { key: 'gross-vertraege', path: '/contracts/list/all', sees: 'Fernseher im Wohnzimmer', scenario: crowd, light: true },
  { key: 'gross-suche', path: '/contracts/list/all?q=Keller', sees: /Treffer/, scenario: crowd },
  { key: 'gross-filter', path: '/contracts/list/all?category=climate', sees: /Treffer/, scenario: crowd },
  { key: 'gross-raeume', path: '/contracts/list/all?group=room', sees: 'Werkstatt', scenario: crowd },
];
