import { describe, expect, it } from 'vitest';
import templates from '../../../../../examples/time-templates-v1.json?raw';
import media from '../../../../../examples/media-templates-v1.json?raw';
import presence from '../../../../../examples/presence-templates-v1.json?raw';
import { declarativeParameterSchema } from '@/features/authoring/catalog';
import { asObject } from '@/features/authoring/model';
import { inColumns } from '@/lib/byPlace';
import { isObject, type JsonObject } from '@/lib/json';
import { pairHints, pairsOf, valueIssues } from './LimitsPage';

function shipped(file: string, id: string): JsonObject {
  const found: JsonObject[] = [];
  const visit = (value: unknown) => { if (Array.isArray(value)) value.forEach(visit); else if (isObject(value)) { if (value.type_id === id && value.outputs) found.push(value); else Object.values(value).forEach(visit); } };
  visit(JSON.parse(file)); return found[0]!;
}
const properties = (definition: JsonObject) => asObject(declarativeParameterSchema(definition).properties);

describe('all values of a contract (#346)', () => {
  const brightness = shipped(templates, 'outdoor.brightness'); const fields = properties(brightness);
  const values = { spring_dark: 300, spring_bright: 500, summer_dark: 400, summer_bright: 600, autumn_dark: 300, autumn_bright: 500, winter_dark: 200, winter_bright: 1400 };

  it('finds the eight values of the outdoor brightness and explains each pair', () => {
    expect(Object.keys(fields)).toHaveLength(8); expect(pairsOf(brightness)).toHaveLength(4);
    const hints = pairHints(brightness, fields, values);
    expect(hints.spring_bright).toBe('Dunkel unter 300 lx, hell ab 500 lx. Dazwischen bleibt es, wie es war.');
    expect(hints.winter_bright).toContain('hell ab 1.400 lx'); expect(Object.keys(hints)).toHaveLength(4);
  });
  it('refuses at the field what the server would refuse', () => {
    expect(valueIssues(brightness, fields, values, '/v')).toEqual([]);
    const swapped = valueIssues(brightness, fields, { ...values, spring_dark: 500 }, '/v');
    expect(swapped.map(issue => issue.path)).toEqual(['/v/spring_dark', '/v/spring_bright']); expect(pairHints(brightness, fields, { ...values, spring_dark: 500 }).spring_bright).toBeUndefined();
    expect(valueIssues(brightness, fields, { ...values, winter_dark: -1 }, '/v')[0]).toMatchObject({ path: '/v/winter_dark', code: 'parameter.less_than' });
    expect(valueIssues(brightness, fields, { ...values, winter_dark: NaN }, '/v')[0]!.code).toBe('parameter.missing');
  });
  it('knows switching values in watts and never pairs one value twice', () => {
    const pc = shipped(media, 'device.pc_state');
    expect(pairHints(pc, properties(pc), { power_off_w: 20, power_on_w: 60, host_grace_s: 5 }).power_on_w).toBe('Aus unter 20 W, an ab 60 W. Dazwischen bleibt es, wie es war.');
    expect(pairsOf(shipped(presence, 'presence.distance_band')).map(pair => pair.low)).toEqual(['lower_1', 'lower_2', 'lower_3']);
  });
});

it('keeps every block in its column when only the texts change (#346)', () => {
  const blocks = (note: string): [string, string[]][] => [['Küche', [note, 'b', 'c']], ['Bad', ['a']], ['Flur', ['a']], ['Büro', ['a', 'b']]];
  const names = (note: string) => inColumns(blocks(note)).map(column => column.map(([name]) => name));
  expect(names('kurz')).toEqual([['Küche', 'Büro'], ['Bad', 'Flur']]); expect(names('eine sehr lange Meldung')).toEqual(names('kurz'));
});
