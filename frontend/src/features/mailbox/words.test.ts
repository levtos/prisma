import { describe, expect, it } from 'vitest';
import type { JsonObject } from '@/lib/json';
import { openTitles, patchWords, shownWord, storedWord, wordLists, wordOwner } from './words';

const flow = (settings: JsonObject, type_version = 3): JsonObject => ({ contract_id: 'sleep.flow.example', type_id: 'sleep.flow', type_version, enabled: true, inputs: [], parameters: { keep: 'me', wake_settings: settings } });
const saved = (owner: JsonObject, lists: ReturnType<typeof wordLists>['lists']) => (patchWords({ contracts: [owner] }, owner, lists).contracts as JsonObject[])[0]!.parameters as JsonObject;

describe('words for whole days', () => {
  it('reads a word without stars and keeps stored patterns untouched', () => {
    expect(shownWord('*Urlaub*')).toBe('Urlaub');
    expect(shownWord('Urlaub*')).toBe('Urlaub*');
    expect(storedWord('Urlaub', '*Urlaub*')).toBe('*Urlaub*');
    expect(storedWord('Frei', 'Frei')).toBe('Frei');
    expect(storedWord(' Kur ')).toBe('*Kur*');
    expect(storedWord('Kur*')).toBe('Kur*');
  });

  it('offers only stored whole-day titles that have no meaning yet', () => {
    const owner = flow({ vacation_pattern: ['*Urlaub*'], sick_pattern: [], absent_pattern: [], calendar_skip_titles: ['Frei', 'urlaub', 'Auszeit'] });
    expect(openTitles(owner)).toEqual(['Auszeit']);
  });

  it('assigns a title without changing whether the day is free or anything else', () => {
    const owner = flow({ vacation_pattern: ['*Urlaub*'], sick_pattern: ['*Krank*'], absent_pattern: [], calendar_skip_titles: ['Auszeit'], wake_floor: '05:00' });
    const { lists } = wordLists(owner);
    const parameters = saved(owner, { ...lists, absent_pattern: ['Auszeit'] });
    expect(parameters).toEqual({ keep: 'me', wake_settings: { vacation_pattern: ['*Urlaub*'], sick_pattern: ['*Krank*'], absent_pattern: ['Auszeit'], calendar_skip_titles: ['Auszeit'], wake_floor: '05:00' } });
  });

  it('keeps the single word of an old sleep flow and needs exactly one active flow', () => {
    const old = flow({ vacation_pattern: '*Ferien*' }, 1);
    expect(wordLists(old).keys).toEqual(['vacation_pattern']);
    expect(wordOwner({ contracts: [old, flow({})] })).toBeNull();
    expect(wordOwner({ contracts: [old] })).toBe(old);
  });
});
