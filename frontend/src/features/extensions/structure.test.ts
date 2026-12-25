import { describe, expect, it } from 'vitest';
import { validateField } from '@/components/field/model';
import outlines from './shipped-outlines.fixture.json';
import { firstTrial, leavesOf, sections, swapTool, trial, type Context, type Data, type Group, type Schema, type ToolHead } from './structure';

const files = Object.entries(outlines.files as unknown as Record<string, { document: Data; schema: number }>);
const schemas = outlines.schemas as unknown as Schema[];
const context: Context = {
  tools: files.filter(([name]) => name.startsWith('tool:')).map(([name, file]) => ({ value: name.slice(5), label: (file.document.text as { name: string }).name })),
  blueprints: files.filter(([name]) => !name.startsWith('tool:')).map(([name, file]) => ({ value: name, label: (file.document.text as { name: string }).name })),
  heads: Object.fromEntries(files.filter(([name]) => name.startsWith('tool:')).map(([name, file]) => [name.slice(5), file.document as unknown as ToolHead])),
};
const RAW_SENTENCE = /\{[a-z][a-z0-9_]*\}/;
const every = (groups: Group[]): Group[] => groups.flatMap(group => [group, ...every(group.groups)]);
/** A text key that reached the screen means a field without words. */
const RAW = /extensions\.|field\.|ux\./;

describe.each(files)('%s', (_, file) => {
  const groups = sections(file.document, schemas[file.schema]!, context);
  const probe = trial(file.document, schemas[file.schema]!, firstTrial(file.document, '2026-01-05T08:00:00Z'));

  it('has words for every field, group and button', () => {
    const found = every([...groups, ...probe]);
    const texts = [
      ...leavesOf([...groups, ...probe]).flatMap(leaf => [leaf.model.label, leaf.model.help, ...(leaf.model.choices ?? []).map(choice => choice.label)]),
      ...found.flatMap(group => [group.title, group.help ?? '', group.add?.label ?? '', ...(group.add?.choices ?? []).map(choice => choice.label), ...(group.drop ?? []).map(entry => entry.label)]),
    ];
    expect(texts.filter(text => RAW.test(text))).toEqual([]);
    expect(leavesOf(groups).filter(leaf => !leaf.model.label.trim() || !leaf.model.help.trim()).map(leaf => leaf.model.name)).toEqual([]);
  });

  it('shows the sentences without the names of the file', () => {
    const raw = leavesOf(groups).filter(leaf => leaf.path[0] === 'text' && RAW_SENTENCE.test(String(leaf.value)));
    expect(raw.map(leaf => `${leaf.model.name}: ${String(leaf.value)}`)).toEqual([]);
  });

  it('accepts what the shipped file already says', () => {
    const wrong = leavesOf(groups).flatMap(leaf => validateField(leaf.model, leaf.value).map(error => `${leaf.model.name}: ${error.message}`));
    expect(wrong).toEqual([]);
  });

  it('writes every unchanged field back as it was', () => {
    const changed = leavesOf(groups).filter(leaf => {
      const before = leaf.path.reduce<unknown>((value, key) => (value as Record<string, unknown> | undefined)?.[key as string], file.document);
      const after = leaf.write(leaf.value);
      // A moment may be written shorter (".500Z" for ".500000Z"); it stays the same moment.
      if (before === undefined || before === null) return false;
      if (leaf.model.kind === 'instant') return Date.parse(String(after)) !== Date.parse(String(before));
      return JSON.stringify(after) !== JSON.stringify(before);
    });
    expect(changed.map(leaf => leaf.model.name)).toEqual([]);
  });
});

describe('the pace of a blueprint', () => {
  const [, recipe] = files.find(([name]) => name.startsWith('climate_dew_point@'))!;
  const [, tool] = files.find(([name]) => name.startsWith('tool:'))!;
  const pace = (file: { document: Data; schema: number }) => leavesOf(sections(file.document, schemas[file.schema]!, context)).filter(leaf => leaf.path[0] === 'schedule');

  it('offers two optional times and leaves the dates to the file', () => {
    expect(pace(recipe).map(leaf => leaf.model.label)).toEqual(['Mindestabstand', 'Längste Wartezeit']);
    expect(pace(recipe).map(leaf => leaf.write(''))).toEqual([undefined, undefined]);
    expect(pace(recipe)[0]!.write('10')).toBe(10);
    expect(validateField(pace(recipe)[0]!.model, '')).toEqual([]);
    expect(validateField(pace(recipe)[0]!.model, '0')).toHaveLength(1);
  });

  it('has no place in a tool', () => expect(pace(tool)).toEqual([]));
});

describe('a tool fed by the file above it', () => {
  const port = (label: string, more: object = {}) => ({ type: 'number', label, help: label, ...more });
  const head = { inputs: { one: port('Eins') }, settings: { limit: port('Grenze', { default: 3 }) }, outputs: { sum: port('Summe') } } as unknown as ToolHead;
  const [, recipe] = files.find(([name]) => name.startsWith('climate_dew_point@'))!;
  const document = { ...recipe.document, compute: { ...(recipe.document.compute as Data), steps: { own: { use: 'fed@1', take: 'sum', with: { one: '' } } } } };
  const found = every(sections(document, schemas[recipe.schema]!, { ...context, heads: { ...context.heads, 'fed@1': head } }));

  it('offers the settings of the tool beside its inputs', () => {
    const feeds = found.find(group => group.path.join('.') === 'compute.steps.own.with')!;
    expect(feeds.add!.choices!.map(choice => choice.label)).toEqual(['Grenze']);
  });

  it('keeps a fed setting when the tool is replaced, and invents none', () => {
    expect(swapTool({ take: 'sum', with: { one: 'a', limit: 'own' } }, 'fed@2', head).with).toEqual({ one: 'a', limit: 'own' });
    expect(swapTool({ take: 'sum', with: { one: 'a' } }, 'fed@2', head).with).toEqual({ one: 'a' });
  });
});
