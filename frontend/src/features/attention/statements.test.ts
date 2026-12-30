import { describe, expect, it } from 'vitest';
import { askContract } from '@/features/ask/ask';
import { inputText } from '@/features/contracts/inputPresentation';
import { contractFieldValue } from '@/features/contracts/presentation';
import type { Detail } from '@/features/contracts/detail/useDetail';
import { reportOf } from '@/features/contracts/detail/why';
import { displayValue } from '@/lib/status';
import { shownValue } from '@/features/extensions/server';
import { answersOf, type Template } from '@/features/expert/templates';
import { sourceItems, type CurrentSource } from '@/features/sources/pages/model';
import { restingSources } from '@/features/sources/pages/resting';
import type { Envelope, FieldValue, Registry } from '@/lib/types';
import { needItems, waitsForTitle } from './attention';

const now = Date.parse('2027-12-21T08:23:00+01:00');
const field = (value: unknown, more: object = {}) => ({ status: 'valid', value, quality: 'healthy', reasons: [], evidence: [], ...more }) as unknown as FieldValue;
const hint = { complete: false, hints: [{ code: 'catalog_assignment_missing', message: '' }] };
const envelope = (id: string, fields: Record<string, FieldValue>, health = 'healthy') => ({ contract_id: id, contract_health: health, type: { id: 'x', version: 1 }, fields }) as unknown as Envelope;

/** One player whose title feeds three contracts, as at home. */
const contracts = ['one', 'two', 'three'].map(id => ({ contract_id: id, type_id: 'media.homepods_class', type_version: 1, display_name: `Lautstärke ${id}`, enabled: true, inputs: [{ name: 'title', ref: 'player.title' }] }));
const adapters = { 'player.state': { kind: 'ha_state', ha_entity_id: 'media_player.example' }, 'player.title': { kind: 'ha_attribute', ha_entity_id: 'media_player.example', ha_attribute: 'media_title' }, 'player.volume': { kind: 'ha_attribute', ha_entity_id: 'media_player.example', ha_attribute: 'volume_level' } };
const config = { contracts, definitions: [], sources: Object.keys(adapters).map(source_id => ({ source_id, display_name: source_id === 'player.volume' ? 'verstaerker_volume' : source_id })), bindings: Object.entries(adapters).map(([source_id, adapter]) => ({ binding_id: source_id, source_id, adapter })) } as unknown as Registry;
const reported = (source_id: string, value: unknown, more: object = {}) => ({ source_id, value, availability: 'available', received_at: new Date(now - 60_000).toISOString(), ...more }) as unknown as CurrentSource;

describe('one cause is one entry (#345)', () => {
  const reports = new Map<string, unknown>([['player.state', 'playing'], ['player.title', 'Beispieltitel']]);
  const list = (live: Record<string, Envelope>) => needItems({ config, live, asked: contracts.map(row => askContract(row, { config, live, now, reports })), reports, now });
  it('asks once how loud a new song shall be, however many contracts wait for it', () => {
    const live = Object.fromEntries(contracts.map(row => [row.contract_id, envelope(row.contract_id, { value: field(null, { status: 'unknown', configuration: hint }) })]));
    const needs = list(live);
    expect(needs.map(need => need.title)).toEqual(['Neues Lied: Beispieltitel. Wie laut soll es sein?']);
    expect(needs[0]!.action).toEqual({ to: '/mediathek', label: 'Einordnen' }); expect(waitsForTitle(live.one!)).toBe(true);
  });
  it('asks nothing while the standard gives an answer', () => {
    expect(list(Object.fromEntries(contracts.map(row => [row.contract_id, envelope(row.contract_id, { value: field('normal', { configuration: hint }) })])))).toEqual([]);
  });
});

describe('a device that is off is no fault (#345)', () => {
  const item = (current: CurrentSource[]) => sourceItems(config, current, [], [], now).find(row => row.id === 'player.volume')!;
  it('makes one statement of the missing volume, under a readable name', () => {
    const off = item([reported('player.state', 'off'), reported('player.volume', null, { problem: 'invalid_value' })]);
    expect(off).toMatchObject({ problem: undefined, line: 'Das Gerät ist aus, deshalb gibt es gerade keine Lautstärke.' });
    expect(off.name).not.toMatch(/_/);
    expect(restingSources(config, [reported('player.state', 'off')]).get('player.volume')).toBe('off');
  });
  it('still reports a player that plays and does not name its volume', () => {
    const broken = item([reported('player.state', 'playing'), reported('player.volume', null, { problem: 'invalid_value' })]);
    expect(broken.resting).toBeUndefined(); expect(broken.problem).toBeTruthy();
    expect(item([reported('player.state', 'off', { availability: 'unavailable' }), reported('player.volume', null, { availability: 'unavailable' })]).problem).toBeTruthy();
  });
});

describe('a source that never reported (#346)', () => {
  const silent = { contracts: [{ ...contracts[0], inputs: [{ name: 'title', ref: 'player.volume' }] }], definitions: [], sources: [{ source_id: 'player.volume', display_name: 'Fühler' }], bindings: [{ binding_id: 'b', source_id: 'player.volume', adapter: adapters['player.volume'] }] } as unknown as Registry;
  const ask = (config: Registry) => {
    const live = { one: envelope('one', { value: field(null, { status: 'unknown', reasons: [{ code: 'input_unavailable', input: 'title', source_id: 'player.volume', since: new Date(now - 3_600_000).toISOString(), evidence: [] }] }) }, 'degraded') };
    return needItems({ config, live, asked: [askContract(contracts[0]!, { config, live, now, reports: new Map() })], sources: sourceItems(config, [], [], [], now), now });
  };
  it('is described here in the words of the list of sources', () => {
    expect(ask(silent)).toMatchObject([{ title: 'Fühler hat noch nichts gemeldet', text: 'Bisher ist kein Wert angekommen.', source: { reason: 'Noch keine Meldung.' } }]);
    const manual = { ...silent, sources: [{ source_id: 'player.volume', display_name: 'Besuch', origin: 'manual' }] } as unknown as Registry;
    expect(ask(manual)).toMatchObject([{ title: 'Besuch: Deine Angabe fehlt', source: { reason: 'Hier fehlt deine Angabe.' } }]);
  });
});

describe('no internal value in a report (#345)', () => {
  const calendar = { contracts: [{ contract_id: 'reader', type_id: 'custom', type_version: 1, inputs: [] }, { contract_id: 'phase', type_id: 'day.phase', type_version: 1 }, { contract_id: 'window', type_id: 'opening.single_contact', type_version: 1 }], sources: [], bindings: [] } as unknown as Registry;
  const text = (inputName: string, value: unknown, ref = 'source.value', kind: 'source' | 'contract' = 'source') => inputText({ kind, id: ref, ref, inputName }, field(value), envelope('reader', {}), calendar);
  it('reads times, weekdays, days off, phases and openings in words', () => {
    expect(text('minute', 657)).toMatch(/10:57/); expect(text('weekday', 5)).toBe('Freitag');
    expect(text('value', 'forenoon', 'phase.value', 'contract')).not.toMatch(/forenoon/);
    expect(text('value', 'closed', 'window.value', 'contract')).toBe('zu'); expect(text('value', 'tilted', 'window.value', 'contract')).toBe('gekippt');
    expect(text('holidays', { events: [] })).toMatch(/^Keine Termine|^Mehrere/i); expect(text('anything', { raw: ['x'] })).not.toMatch(/raw|\[|\{/);
  });
});

describe('one fact, one wording on every page (#346)', () => {
  const house = {
    contracts: [{ contract_id: 'reader', type_id: 'own.rule', type_version: 1, inputs: [{ name: 'warmth', ref: 'kitchen.warmth' }] }, { contract_id: 'where', type_id: 'presence.location', type_version: 1 }],
    definitions: [{ type_id: 'own.rule', type_version: 1, inputs: [{ name: 'warmth', schema: { type: 'number', unit: null } }] }],
    sources: [{ source_id: 'kitchen.warmth', display_name: 'Küche', value_schema: { type: 'number', unit: '°C' } }], bindings: [],
  } as unknown as Registry;
  const input = { kind: 'source', id: 'kitchen.warmth', ref: 'kitchen.warmth', inputName: 'warmth', name: 'Küche', href: '/x', sourceIndex: 0, role: '' } as const;
  const own = { ...envelope('reader', {}), type: { id: 'own.rule', version: 1 } } as unknown as Envelope;
  it('shows a number in the unit of its source when the rule names none', () => {
    expect(inputText(input, field(19.75), own, house)).toBe('19,8 °C');
    expect(shownValue(19.75, now, '°C')).toBe('19,8 °C'); expect(shownValue(58, now, 'lx')).toBe('58 lx');
  });
  it('calls the answer of another contract what its own page calls it', () => {
    expect(inputText({ ...input, kind: 'contract', id: 'where', ref: 'where.value', inputName: 'where' }, field('away'), own, house)).toBe('Unterwegs');
  });
  it('names each part of the day as the day phase page does', () => {
    for (const [phase, name] of [['late_morning', 'Spätmorgen'], ['early_morning', 'Frühmorgen'], ['late_evening', 'Spätabend'], ['night', 'Nacht']] as const)
      expect(contractFieldValue('day.phase', 'value', field(phase))).toBe(name);
  });
  it('reads the borders of the day without the words of the code', () => {
    expect(displayValue(field({ '2026-12-25': { at: '2026-12-25T05:16:00+01:00', source: 'sun2', provisional: false } }))).toBe('25.12.2026: Zeitpunkt: 25.12.2026, 05:16; Quelle: Sonne aus Home Assistant; Vorläufig: Nein');
    expect(displayValue(field({ source: 'my own word' }))).toBe('Quelle: my own word');
  });
  it('says a source is silent only when the server said so', () => {
    const detail = { inputs: {}, refused: new Set(), envelope: own, config: house, now } as unknown as Detail;
    expect(reportOf(input, detail).title).toBe('„Küche“ gehört zu dieser Antwort.');
    expect(reportOf(input, { ...detail, inputs: { warmth: field(null, { status: 'unknown' }) } }).title).toMatch(/liefert gerade keinen Wert/);
  });
});

describe('templates of your own (#345)', () => {
  const template = (value: object) => ({ typeId: 'own.phase', version: 1, shipped: false, name: 'Eigene Phase', fields: { value } }) as unknown as Template;
  it('names the values with your words, then with the ones Prisma knows, and never breaks', () => {
    expect(answersOf(template({ type: 'enum', value_catalog: ['late_night', 'quiet'], legend: { quiet: { display_name: 'ganz leise' } } }))).toEqual(['späte Nacht', 'ganz leise']);
    expect(answersOf(template({ type: 'enum', value_catalog: ['late_night', 'zz_unknown'] }))).toEqual([]);
  });
});


it('distinguishes a missing brightness from a missing lamp (#380)', () => {
  const lamp = { ...config, bindings: [
    { source_id: 'player.state', adapter: { kind: 'ha_state', ha_entity_id: 'light.example' } },
    { source_id: 'player.volume', adapter: { kind: 'ha_attribute', ha_entity_id: 'light.example', ha_attribute: 'brightness' } },
  ] } as unknown as Registry;
  const item = (state: string, availability: string) => sourceItems(lamp, [
    reported('player.state', state), reported('player.volume', null, { availability, problem: 'invalid_value' }),
  ], [], [], now).find(row => row.id === 'player.volume')!;
  expect(item('off', 'unknown')).toMatchObject({ line: 'Lampe ist aus', problem: undefined });
  expect(item('on', 'unknown').line).toBe('Gerade kein Wert. Das Gerät ist erreichbar');
  for (const outage of ['absent', 'unavailable']) expect(item('off', outage).line).toBe('Nicht erreichbar.');
});
