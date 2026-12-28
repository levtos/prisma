import { describe, expect, it } from 'vitest';
import { restingSources } from '@/features/sources/pages/resting';
import type { CurrentSource } from '@/features/sources/pages/model';
import type { Envelope } from '@/lib/types';
import type { Json } from '@/lib/json';
import { rightNow } from '@/features/overview/blocks';
import { askContract } from './ask';

const now = Date.parse('2027-12-21T08:23:00+01:00');
const contact = (contract_id: string, display_name: string) => ({ contract_id, type_id: 'opening.dual_contact', display_name, inputs: [] });
const zone = (name: string) => ({ contract_id: 'zone', type_id: 'opening_zone.facts', display_name: name, inputs: [{ ref: 'bath' }, { ref: 'kitchen' }] });
const field = (value: unknown) => ({ status: value === null ? 'unknown' : 'valid', value, reasons: [], evidence: [] });
const envelope = (contract_id: string, fields: Record<string, unknown>) => ({ contract_id, contract_health: 'healthy', type: { id: 't', version: 1 }, fields: Object.fromEntries(Object.entries(fields).map(([name, value]) => [name, field(value)])) }) as unknown as Envelope;
const asked = (name: string, bath: string, kitchen: string, facts: Record<string, unknown>) => {
  const row = zone(name); const contracts = [row, contact('bath', 'Fenster im Bad'), contact('kitchen', 'Fenster in der Küche')];
  const live = { zone: envelope('zone', facts), bath: envelope('bath', { value: bath }), kitchen: envelope('kitchen', { value: kitchen }) };
  return askContract(row, { config: { contracts } as never, live, now });
};

describe('open and tilted windows are two questions (#365 point 12)', () => {
  it('keeps the tilted window when another one is open', () => {
    expect(asked('Fenster', 'open', 'tilted', { any_open: true, any_tilted: true, unclear: false })).toMatchObject({
      question: 'Ist ein Fenster offen?', answer: 'Ja, im Bad', also: { question: 'Ist ein Fenster gekippt?', answer: 'Ja, in der Küche' },
    });
  });
  it('says no to "open" while two are tilted', () => {
    expect(asked('Fenster', 'tilted', 'tilted', { any_open: false, any_tilted: true, unclear: false })).toMatchObject({ answer: 'Nein', also: { answer: 'Ja, 2 sind gekippt' } });
  });
  it('never turns a missing value into a no', () => {
    expect(asked('Fenster', 'tilted', 'tilted', { any_open: null, any_tilted: true, unclear: false })).toMatchObject({ answer: 'Noch unbekannt', known: false, also: { answer: 'Ja, 2 sind gekippt' } });
  });
  it('asks a door zone about tilting only once a door is tilted', () => {
    expect(asked('Türen', 'closed', 'closed', { any_open: false, any_tilted: false, unclear: false }).also).toBeUndefined();
  });
});

describe('a lamp in colour is not broken (#365 point 22)', () => {
  const source = (source_id: string, ha_entity_id: string, ha_attribute?: string): Record<string, Json> => ({ source_id, adapter: ha_attribute ? { kind: 'ha_attribute', ha_entity_id, ha_attribute } : { kind: 'ha_state', ha_entity_id } });
  const config = { bindings: [source('lamp.state', 'light.synthetic'), source('lamp.temperature', 'light.synthetic', 'color_temp_kelvin'), source('lamp.brightness', 'light.synthetic', 'brightness')] };
  const report = (source_id: string, value: unknown, availability = 'available', problem: string | null = null) => ({ source_id, value, availability, problem }) as CurrentSource;
  const rest = (state: string, temperature: CurrentSource) => restingSources(config, [report('lamp.state', state), temperature]).get('lamp.temperature');

  it('rests while the lamp shows a colour, also when the empty value could not be converted', () => {
    expect(rest('on', report('lamp.temperature', null))).toBe('colour');
    expect(rest('on', report('lamp.temperature', null, 'unknown', 'invalid_value'))).toBe('colour');
    expect(rest('off', report('lamp.temperature', null, 'unknown', 'invalid_value'))).toBe('off');
  });
  it('still reports a lamp that is gone or says something wrong', () => {
    expect(rest('unavailable', report('lamp.temperature', null, 'unavailable'))).toBeUndefined();
    expect(rest('unknown', report('lamp.temperature', null, 'unknown'))).toBeUndefined();
    expect(rest('on', report('lamp.temperature', 'warm', 'unknown', 'invalid_value'))).toBeUndefined();
    expect(restingSources(config, [report('lamp.state', 'on'), report('lamp.brightness', null, 'unknown', 'invalid_value')]).get('lamp.brightness')).toBeUndefined();
  });
});

describe('what somebody pinned stands on the overview (#365 point 13)', () => {
  const row = (id: string, typeId: string) => ({ id, typeId, question: `${id}?`, enabled: true, known: true }) as Parameters<typeof rightNow>[0][number];
  const asked = [row('a', 'custom.first'), row('b', 'presence.household_occupied'), row('c', 'custom.second'), row('d', 'custom.third'), row('e', 'custom.fourth'), row('f', 'custom.fifth')];

  it('keeps their order and is not limited to four', () => {
    expect(rightNow(asked, ['f', 'a', 'b', 'c', 'd']).map(item => item.id)).toEqual(['f', 'a', 'b', 'c', 'd']);
  });
  it('chooses by itself without a choice, also once every pinned contract is gone', () => {
    expect(rightNow(asked).map(item => item.id)).toHaveLength(4);
    expect(rightNow(asked, ['gone'])).toEqual(rightNow(asked));
  });
});
