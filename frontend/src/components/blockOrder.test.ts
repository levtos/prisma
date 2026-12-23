import { describe, expect, it } from 'vitest';
import { columns, readArrangement, storedArrangement } from './blockOrder';

const ids = ['contracts', 'dayphase', 'events'];
describe('arrangement of the overview', () => {
  it('keeps an order made before 2.0 and puts new blocks in their usual place', () => {
    const kept = readArrangement({ order: ['events', 'actions', 'contracts'], spans: { events: 3, contracts: 3, actions: 1 } }, ids);
    expect(kept.order).toEqual(['events', 'contracts', 'dayphase']);
    expect(kept.width).toEqual({ contracts: 'half', dayphase: 'half', events: 'half' });
  });
  it('survives saving and reading, also with a full width', () => {
    const chosen = { order: ['dayphase', 'contracts', 'events'], width: { contracts: 'half', dayphase: 'full', events: 'half' } } as const;
    expect(readArrangement(JSON.parse(JSON.stringify(storedArrangement({ order: [...chosen.order], width: { ...chosen.width } }))), ids)).toEqual(chosen);
  });
  it('ignores broken entries', () => { expect(readArrangement('x', ids).order).toEqual(ids); expect(readArrangement({ order: [1, 'foreign', 'events', 'events'] }, ids).order).toHaveLength(3); });
  it('splits half blocks into two columns around full ones', () => {
    expect(columns({ order: ids, width: { contracts: 'half', dayphase: 'half', events: 'half' } })).toEqual([[['contracts'], ['dayphase', 'events']]]);
    expect(columns({ order: ids, width: { contracts: 'half', dayphase: 'full', events: 'half' } })).toEqual([[['contracts'], []], 'dayphase', [['events'], []]]);
  });
});
