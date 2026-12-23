import { describe, expect, it } from 'vitest';
import type { Envelope } from '@/lib/types';
import { askContract, questionOf, questionOfType } from './ask';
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
    expect(ask(contract('device.power', 'Trockner'), { value: true })).toMatchObject({ title: 'Trockner: Ist es an?', answer: 'Ja' });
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
