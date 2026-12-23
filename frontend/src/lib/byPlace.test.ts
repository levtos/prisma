import { describe, expect, test } from 'vitest';
import { byPlace } from './byPlace';

type Item = { name: string; room: string; topic: string };
const item = (name: string, room: string, topic = 'Klima'): Item => ({ name, room, topic });
const group = (items: Item[]) => byPlace(items, i => i.room, i => i.topic, { all: 'Wohnung', rest: 'Außerdem' }).map(([title, list]) => [title, list.map(i => i.name)]);

describe('byPlace', () => {
  test('a short list stays whole', () => {
    expect(group([item('a', 'Bad'), item('b', 'Küche')])).toEqual([['Wohnung', ['a', 'b']]]);
    expect(group([])).toEqual([]);
  });

  test('rooms come first, then what has no room by topic, single rows together', () => {
    const items = [item('a', 'Küche'), item('b', 'Bad'), item('c', ''), item('d', 'Küche'), item('e', ''), item('f', 'Flur'), item('g', 'Bad'), item('h', '', 'Medien')];
    expect(group(items)).toEqual([['Bad', ['b', 'g']], ['Küche', ['a', 'd']], ['Klima', ['c', 'e']], ['Außerdem', ['f', 'h']]]);
  });

  test('when every room has one row only, no headings per row appear', () => {
    const items = Array.from({ length: 9 }, (_, n) => item(String(n), `Raum ${n}`));
    expect(group(items)).toHaveLength(1);
    expect(group(items)[0]![0]).toBe('Wohnung');
  });
});
