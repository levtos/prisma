import { expect, it } from 'vitest';
import { nextPhaseText, placeLabels, spanText } from './barModel';
import { peopleOf, personText } from './people';

it('never lets a sun time touch the now line, the other time or the edge, at any time and width', () => {
  for (const width of [280, 298, 500, 900]) {
    // Shortest winter day, equinox and longest summer day as shares of the bar.
    for (const [rise, set] of [[0.128, 0.455], [0.04, 0.545], [0, 0.68]] as const) {
      for (let now = 0; now <= width; now += 1) {
        const labels = placeLabels([rise * width, set * width], now, width, 58);
        for (const label of labels) {
          expect(label.start, `${width} ${now}`).toBeGreaterThanOrEqual(0);
          expect(label.end, `${width} ${now}`).toBeLessThanOrEqual(width);
          expect(label.end <= now || label.start >= now, `line ${width} ${rise} ${now}`).toBe(true);
        }
        const [first, second] = labels.toSorted((a, b) => a.start - b.start);
        expect(first!.end, `labels ${width} ${rise} ${now}`).toBeLessThanOrEqual(second!.start);
      }
    }
  }
});

it('says durations and the next phase in plain words', () => {
  expect(spanText(10 * 60_000)).toBe('10 Minuten');
  expect(spanText(60_000)).toBe('1 Minute');
  expect(spanText(60 * 60_000)).toBe('1 Stunde');
  expect(spanText(125 * 60_000)).toBe('2 Stunden und 5 Minuten');
  expect(nextPhaseText('forenoon', 10 * 60_000)).toBe('In 10 Minuten beginnt der Vormittag.');
  expect(nextPhaseText('night', 10_000)).toBe('Gleich beginnt die Nacht.');
});

it('takes people only from presence contracts and never guesses a state', () => {
  const contract = (contract_id: string, type_id: string) => ({ contract_id, type_id, enabled: true });
  const field = (value: unknown, status = 'valid') => ({ enabled: true, fields: { value: { value, status } } }) as never;
  const config = { contracts: [contract('presence.mika.location', 'presence.location'), contract('presence.mila.location', 'presence.location'), contract('sleep.mila.state', 'sleep.state_view')] } as never;
  const people = peopleOf(config, { 'presence.mika.location': field('parents'), 'presence.mila.location': field('home'), 'sleep.mila.state': field('sleep') });
  expect(people.map(personText)).toEqual(['Mika ist unterwegs', 'Mila schläft']);
  expect(new Set(people.map(person => person.figure)).size).toBe(2);
  expect(peopleOf(config, { 'presence.mika.location': field('home', 'unknown') }).map(person => person.state)).toEqual(['unknown', 'unknown']);
  expect(peopleOf(config, null, true).every(person => person.state === 'unknown')).toBe(true);
  expect(peopleOf({ contracts: [contract('a', 'presence.location'), contract('b', 'presence.location')] } as never, {})).toEqual([]);
});
