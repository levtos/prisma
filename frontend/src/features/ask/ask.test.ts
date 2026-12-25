import { describe, expect, it } from 'vitest';
import type { Envelope } from '@/lib/types';
import { answerName, askContract, questionOf, questionOfType } from './ask';
import { answerWord, readableName } from './shipped';
import { stateWord } from '@/lib/valueText';
import { placeInName, placePhrase } from './words';

const now = Date.parse('2027-12-21T08:23:00+01:00');
const contract = (type_id: string, display_name: string, more: object = {}) => ({ contract_id: 'x', type_id, display_name, inputs: [], ...more });
const live = (fields: Record<string, unknown>, more: object = {}) => ({ x: { contract_id: 'x', contract_health: 'healthy', type: { id: 't', version: 1 }, fields: Object.fromEntries(Object.entries(fields).map(([name, value]) => [name, { status: value === null ? 'unknown' : 'valid', value, reasons: [], evidence: [], ...more }])) } as unknown as Envelope });
const ask = (row: ReturnType<typeof contract>, fields?: Record<string, unknown>, more?: object) => askContract(row, { config: { contracts: [row] } as never, live: fields ? live(fields, more) : {}, now });

describe('questions and answers', () => {
  it('asks only where the kind of contract fixes the meaning', () => {
    expect(questionOf(contract('presence.household_occupied', 'A'), { config: null })).toBe('Ist jemand zu Hause?');
    expect(ask(contract('custom.fact', 'Eigene Angabe'))).toMatchObject({ question: null, title: 'Eigene Angabe' });
  });
  it('asks every shipped template in everyday words', () => {
    expect(ask(contract('media.tv_usage', 'Fernseher'), { value: 'streaming' })).toMatchObject({ title: 'Wofür wird der Fernseher genutzt?', answer: 'Für Filme und Serien' });
    expect(ask(contract('device.power', 'Trockner'), { value: true })).toMatchObject({ title: 'Ist der Trockner an?', answer: 'Ja' });
    expect(ask(contract('media.privacy_facts', 'media.privacy_facts'), { private_time: false, active: true })).toMatchObject({ name: 'Privatsphäre', title: 'Soll es gerade privat sein?', answer: 'Ja' });
  });
  it('covers every template Prisma ships', () => {
    const shipped = Object.values(import.meta.glob<string>('../../../../examples/*.json', { query: '?raw', import: 'default', eager: true }))
      .flatMap(text => [...text.matchAll(/"type_id":\s*"([a-z_]+\.[a-z_]+)"/g)].map(match => match[1]!));
    const silent = [...new Set(shipped)].filter(id => id !== 'sleep.flow' && !id.startsWith('test.') && !questionOfType(id));
    expect(shipped.length).toBeGreaterThan(80);
    expect(silent).toEqual([]);
  });
  it('uses an article only for words it knows', () => {
    expect(ask(contract('opening.single_contact', 'Wohnungstür'), { value: 'closed' })).toMatchObject({ title: 'Ist die Wohnungstür zu?', answer: 'Ja' });
    expect(ask(contract('opening.single_contact', 'Fenster im Bad'), { value: 'closed' })).toMatchObject({ title: 'Ist das Fenster im Bad offen?', answer: 'Nein' });
    expect(ask(contract('opening.single_contact', 'Kontakt 7'), { value: 'open' })).toMatchObject({ title: 'Kontakt 7: offen oder zu?', answer: 'Offen' });
  });
  it('finds the place in the name first and never invents a preposition', () => {
    expect(placeInName('Temperatur im Bad')).toBe('im Bad'); expect(placeInName('Temperatur')).toBeNull();
    expect(placePhrase('Küche')).toBe('in der Küche'); expect(placePhrase('Arbeitszimmer')).toBe('im Arbeitszimmer'); expect(placePhrase('Nest 3')).toBeNull();
    expect(ask(contract('climate.room_temperature', 'Temperatur im Bad'), { value: 21.3 }).title).toBe('Wie warm ist es im Bad?');
  });
  it('never turns a missing value into a no', () => {
    expect(ask(contract('presence.household_occupied', 'A'), { value: null })).toMatchObject({ answer: 'Noch unbekannt', known: false });
    expect(ask(contract('presence.household_occupied', 'A'))).toMatchObject({ answer: 'Noch unbekannt', known: false });
    expect(ask(contract('presence.household_occupied', 'A'), { value: false })).toMatchObject({ answer: 'Nein', known: true });
  });
  it('speaks about waking in clear times', () => {
    expect(ask(contract('wake.plan_view', 'Weckplan'), { status: 'scheduled', next_wake_start: '2027-12-22T07:00:00+01:00' }).answer).toBe('Morgen um 07:00 Uhr');
    expect(ask(contract('sleep.state_view', 'Schlaf'), { value: 'awake', since_at: '2027-12-21T07:10:00+01:00' }).answer).toBe('Ja, seit 07:10 Uhr');
  });
  it('says that a contract is switched off', () => { expect(ask(contract('presence.household_occupied', 'A', { enabled: false }), { value: true })).toMatchObject({ answer: 'Ausgeschaltet', known: false }); });
});

/** A player with its state, title and artist as sources, all of them invented. */
const player = (type_id: string, inputs: [string, string][], display_name = 'Wohnzimmer') => {
  const row = contract(type_id, display_name, { inputs: inputs.map(([name, ref]) => ({ name, ref })) });
  const parts = { state: null, title: 'media_title', artist: 'media_artist', volume: 'volume_level' };
  const config = { contracts: [row], sources: Object.keys(parts).map(source_id => ({ source_id })), bindings: Object.entries(parts).map(([source_id, attribute]) => ({ binding_id: source_id, source_id, adapter: attribute ? { kind: 'ha_attribute', ha_entity_id: 'media_player.example', ha_attribute: attribute } : { kind: 'ha_state', ha_entity_id: 'media_player.example' } })) };
  return (fields: Record<string, unknown>, reports: Record<string, unknown> = {}, more?: object) => askContract(row, { config: config as never, live: live(fields, more), now, reports: new Map(Object.entries(reports)) });
};

describe('answers that say what plays (#345)', () => {
  const song = { state: 'playing', title: 'Beispieltitel', artist: 'Beispielband' };
  it('names title and artist only while something plays or pauses', () => {
    const device = player('media.device_state', [['state', 'state'], ['title', 'title'], ['artist', 'artist']], 'HomePods-Wiedergabe');
    const fields = (value: string) => ({ value, title: 'Beispieltitel', artist: 'Beispielband' });
    expect(device(fields('playing'))).toMatchObject({ title: 'HomePods: Was läuft gerade?', answer: 'Beispieltitel – Beispielband' });
    expect(device(fields('paused')).answer).toBe('Beispieltitel – Beispielband · pausiert');
    // A device that is off keeps the old title. It is no answer.
    expect(device(fields('off')).answer).toBe('Das Gerät ist aus'); expect(device(fields('idle')).answer).toBe('Es läuft nichts');
    expect(device({ value: 'playing' }).answer).toBe('Es läuft etwas');
  });
  it('takes from the inputs what the contract does not say itself', () => {
    const facts = player('media.playback_facts', [['state', 'state'], ['uri', 'title']], 'HomePods-Wiedergabe');
    expect(facts({ playing: true, manual: false }, song)).toMatchObject({ title: 'HomePods: Was läuft gerade?', answer: 'Beispieltitel – Beispielband' });
    expect(facts({ playing: true, manual: false }).answer).toBe('Es läuft etwas');
    expect(facts({ playing: false, manual: false }, { ...song, state: 'idle' }).answer).toBe('Es läuft nichts');
    const loud = player('media.homepods_class', [['title', 'title'], ['artist', 'artist']]);
    expect(loud({ value: 'boost' }, song).answer).toBe('Beispieltitel – Beispielband · Etwas lauter');
    expect(player('media.pc_class', [['title', 'title']])({ value: 'headset' }, song).answer).toBe('Beispieltitel – Beispielband · Eins für Kopfhörer');
  });
  it('asks about private titles in plain words and answers yes or no first', () => {
    const tv = player('media.appletv_class', [['title', 'title']]);
    expect(tv({ value: 'private' }, song)).toMatchObject({ title: 'Läuft auf dem Apple TV ein Porno?', answer: 'Ja · Beispieltitel – Beispielband' });
    expect(tv({ value: 'privat' }).answer).toBe('Ja'); expect(tv({ value: 'normal' }).answer).toBe('Nein');
    const slot = player('media.stash_slot', [['scene', 'title'], ['state', 'state']], 'Stash-Platz 1');
    expect(ask(contract('media.stash_slot', 'Stash-Platz 1'), { value: 'private', active: false }).answer).toBe('Es läuft nichts');
    expect(slot({ value: 'private', active: true }, song).answer).toBe('Beispieltitel – Beispielband · Porno');
  });
  it('says that nothing plays instead of "does not apply", and that is an answer', () => {
    const none = player('media.stash_class', [['title', 'title']])({ value: null }, {}, { status: 'not_applicable' });
    expect(none).toMatchObject({ answer: 'Es läuft nichts', applies: false, unsure: false });
  });
  it('gives both reasons for being quieter', () => {
    const quiet = (door: unknown, track: unknown) => ask(contract('media.quiet_facts', 'Ruhe-Fakten'), { entry_door_open: door, track_muted: track });
    expect(quiet(false, false)).toMatchObject({ title: 'Gibt es gerade einen Grund, leiser zu sein?', answer: 'Nein', known: true });
    expect(quiet(true, false).answer).toBe('Ja, die Haustür ist offen'); expect(quiet(false, true).answer).toBe('Ja, dieses Lied soll stumm sein');
    expect(quiet(true, true).answer).toBe('Ja, die Haustür ist offen und dieses Lied soll stumm sein');
    // One reason is enough for a yes, a no needs both.
    expect(quiet(null, true).answer).toBe('Ja, dieses Lied soll stumm sein'); expect(quiet(null, false)).toMatchObject({ answer: 'Noch unbekannt', known: false });
  });
  it('blames a missing volume on the device that is off, not on the contract', () => {
    const row = contract('custom.volume', 'Lautstärke', { inputs: [{ name: 'volume', ref: 'volume' }] });
    const context = { config: { contracts: [row], sources: [{ source_id: 'volume' }] } as never, now, live: { x: { ...live({ value: null }).x!, contract_health: 'degraded', fields: { value: { status: 'unknown', value: null, reasons: [{ code: 'invalid_value', input: 'volume', since: '' }], evidence: [] } } } as unknown as Envelope } };
    expect(askContract(row, context)).toMatchObject({ answer: 'Noch unbekannt', unsure: true, needsYou: true });
    expect(askContract(row, { ...context, resting: new Map([['volume', 'off' as const]]) })).toMatchObject({ answer: 'Das Gerät ist aus', unsure: false, needsYou: false, applies: false });
  });
});

describe('names (#345)', () => {
  it('asks about the device and does not repeat the state', () => {
    const title = (type: string, name: string) => ask(contract(type, name), { value: true }).title;
    expect(title('device.power', 'Denon an')).toBe('Ist Denon an?');
    expect(title('device.power_state', 'Fernseher an')).toBe('Wird der Fernseher gerade benutzt?');
    expect(title('device.active', 'Kaffeemaschine läuft')).toBe('Läuft die Kaffeemaschine gerade?');
    expect(title('media.device_power_facts', 'HomePods')).toBe('Sind die HomePods an?');
    expect(title('device.charging', 'Handy lädt')).toBe('Lädt das Handy gerade?');
    expect(title('connectivity.binary', 'Router')).toBe('Ist der Router verbunden?');
  });
  it('never shows a technical name', () => {
    expect(readableName('homepods_state: Medienzustand')).toBe('HomePods: Medienzustand');
    expect(readableName('homepods_state')).toBe('HomePods Zustand'); expect(readableName('ps5_title')).toBe('PlayStation Titel');
    for (const own of ['Lampe', 'Fenster im Bad', 'Raum 1.2', 'a']) expect(readableName(own)).toBe(own);
  });
});

/** Every value a shipped template can answer with: its lists and the words its rules put in. */
describe('no code in an answer (#345)', () => {
  type Definition = { type_id: string; type_version: number; schema: { fields: Record<string, { type: string; value_catalog?: string[] }> }; outputs?: Record<string, unknown>; rules?: Record<string, unknown> };
  const files = Object.values(import.meta.glob<string>('../../../../examples/*.json', { query: '?raw', import: 'default', eager: true })).map(text => JSON.parse(text) as unknown);
  const definitions = files.flatMap(file => Array.isArray(file) ? file : (file as { definitions?: unknown[] }).definitions ?? []).filter((row): row is Definition => !!(row as Definition).schema?.fields && !(row as Definition).type_id.startsWith('test.'));
  /** Texts a rule returns as they are; conditions only compare. */
  const results = (rule: unknown): string[] => {
    if (Array.isArray(rule)) return rule.flatMap(results);
    if (!rule || typeof rule !== 'object') return [];
    const row = rule as Record<string, unknown>;
    if (row.op === 'literal') return typeof row.value === 'string' ? [row.value] : [];
    if (['compare', 'in', 'equals', 'and', 'or', 'not'].includes(String(row.op))) return [];
    return ['then', 'else', 'default', 'cases', 'arg', 'args', 'otherwise'].flatMap(key => results(row[key]));
  };
  it('has a German word for every value', () => {
    const raw: string[] = []; let count = 0;
    for (const definition of definitions) {
      const row = contract(definition.type_id, 'Beispiel', { type_version: definition.type_version });
      const name = answerName(definition.type_id, Object.keys(definition.schema.fields)); const field = definition.schema.fields[name];
      if (!field || !['enum', 'text'].includes(field.type) || ['wake.plan_view', 'day.date_offset'].includes(definition.type_id)) continue;
      for (const value of new Set([...field.value_catalog ?? [], ...results(definition.outputs?.[name])])) {
        count++;
        const { answer } = askContract(row, { config: null, live: live({ [name]: value }), now, fields: definition.schema.fields as never });
        if (/^[a-z0-9]+(_[a-z0-9]+)*$/.test(answer) || answer.toLowerCase() === value && !answerWord(definition.type_id, value) && !stateWord(value) || /fehlt|Unbekannter/.test(answer)) raw.push(`${definition.type_id}@${definition.type_version}: ${value} → ${answer}`);
      }
    }
    expect(count).toBeGreaterThan(120);
    expect(raw).toEqual([]);
  });
});
