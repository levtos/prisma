import { describe, expect, it } from 'vitest';
import { askContract } from '@/features/ask/ask';
import { needItems } from '@/features/attention/attention';
import { problemAdvice } from '@/features/overview/overviewModel';
import type { Envelope, Registry } from '@/lib/types';
import { acceptAssumed, acceptsAssumed, assumedHref, refusedAssumptions } from './assumed';
import { currentSourceRows, type CurrentSource } from './model';

const contract = { contract_id: 'synthetic.tv', display_name: 'Beispielvertrag', type_id: 'synthetic.type', type_version: 1, enabled: true, parameters: {}, inputs: [{ name: 'state', ref: 'tv.state' }] };
const config = (enabled = true) => ({
  sources: [{ source_id: 'tv.state', display_name: 'Beispielgerät' }, { source_id: 'tv.title', display_name: 'Beispieltitel' }, { source_id: 'lamp', display_name: 'Lampe' }],
  bindings: ['tv.state', 'tv.title', 'lamp'].map(id => ({ binding_id: `${id}.binding`, source_id: id, adapter: { kind: 'ha_state', ha_entity_id: id === 'lamp' ? 'light.synthetic' : 'media_player.synthetic' } })),
  contracts: [{ ...contract, enabled, inputs: [{ name: 'state', ref: 'tv.state' }, { name: 'title', ref: 'tv.title' }] }],
}) as unknown as Registry;
const live = { [contract.contract_id]: { contract_health: 'degraded', fields: { value: { status: 'unknown', reasons: [{ code: 'input_unknown', source_id: 'tv.state', input: 'state', since: '', detail: '' }] } } } } as unknown as Record<string, Envelope>;
const needs = (refused: string[], enabled = true) => needItems({ config: config(enabled), live, asked: [askContract({ ...contract, enabled } as never, { live, now: 0 } as never)], refused: new Set(refused), now: 0 });

describe('assumed values (#326)', () => {
  it('stores the choice only where it is on and leaves everything else as it is', () => {
    const before = config();
    const on = acceptAssumed(before, ['tv.state'], true);
    expect(acceptsAssumed(on, 'tv.state')).toBe(true);
    expect(acceptsAssumed(on, 'tv.title')).toBe(false);
    expect(acceptAssumed(on, ['tv.state'], false)).toEqual(before);
    expect(JSON.stringify(acceptAssumed(before, ['tv.state', 'lamp'], false))).toBe(JSON.stringify(before));
  });

  it('reads which sources are refused only because of the assumption', () => {
    expect([...refusedAssumptions([{ source_id: 'a', assumed: 'refused' }, { source_id: 'b', assumed: 'accepted' }, { source_id: 'c' }] as CurrentSource[])]).toEqual(['a']);
    expect(refusedAssumptions(undefined).size).toBe(0);
  });

  it('takes only a list from the server and drops broken rows', () => {
    for (const answer of [{}, null, undefined, 'text', { items: [] }]) expect(() => currentSourceRows(answer)).toThrow();
    expect(currentSourceRows([null, 3, {}, { source_id: 'a' }])).toEqual([{ source_id: 'a' }]);
  });

  it('gives one card per device that leads to the setting', () => {
    const items = needs(['tv.state', 'tv.title']);
    expect(items).toHaveLength(1);
    expect(items[0]).toMatchObject({ id: 'assumed:media_player.synthetic', title: 'Beispielgerät: Der Wert ist nur vermutet', affects: ['Beispielvertrag'], action: { to: assumedHref('tv.state') } });
  });

  it('keeps the usual card without an assumption and stays quiet for unused sources', () => {
    expect(needs([]).map(item => item.id)).not.toContain('assumed:media_player.synthetic');
    expect(needs(['lamp']).some(item => item.id.startsWith('assumed:'))).toBe(false);
    expect(needs(['tv.state'], false)).toEqual([]);
  });

  it('names the reason in plain words and links to the setting', () => {
    const reasons = [{ code: 'input_unknown', source_id: 'tv.state', input: 'state', since: '', detail: '' }] as never;
    expect(problemAdvice(reasons, config(), contract.contract_id, new Set(['tv.state']))).toMatchObject({ text: 'Das Gerät vermutet den Wert nur. Prisma verwendet ihn deshalb nicht.', to: assumedHref('tv.state') });
    expect(problemAdvice(reasons, config(), contract.contract_id).text).not.toContain('vermutet');
  });
});
