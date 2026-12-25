import { hasTranslation, t } from '@/i18n';
import { formatNumber, parseNumber, typedValue, validateField, type FieldChoice, type FieldErrors, type FieldModel, type FieldValue } from '@/components/field/model';

/**
 * A tool or blueprint file as labelled fields (design 2.0 §3). The schema of the
 * file decides which fields exist; this module knows no tool category. Pure, so
 * the completeness of labels and help is provable without a browser (N3).
 */
export type Data = Record<string, unknown>;
export type Path = (string | number)[];
export interface Schema {
  $ref?: string; $defs?: Record<string, Schema>; anyOf?: Schema[]; type?: string; const?: unknown; enum?: string[]; pattern?: string;
  properties?: Record<string, Schema>; required?: string[]; additionalProperties?: Schema | boolean; items?: Schema;
  minimum?: number; maximum?: number; exclusiveMinimum?: number;
}
export interface Port { type?: string; label: string; help: string; unit?: string | null; minimum?: number | null; maximum?: number | null; default?: unknown; required?: boolean }
export interface ToolHead { inputs: Record<string, Port>; outputs: Record<string, Port>; settings: Record<string, Port>; tests?: { cases?: Data[] } }
export interface Context { tools: FieldChoice[]; blueprints: FieldChoice[]; heads: Record<string, ToolHead> }

export interface Leaf { path: Path; model: FieldModel; value: FieldValue; write: (raw: FieldValue) => unknown }
export interface Add { label: string; path: Path; named?: boolean; choices?: FieldChoice[]; /** A named step may be done by one of these tools. */ tools?: FieldChoice[]; make: (key?: string, tool?: string) => unknown }
export interface Group { path: Path; title: string; help?: string; leaves: Leaf[]; groups: Group[]; add?: Add; drop?: { label: string; path: Path }[]; remove?: Path }

/** Fields that belong to the file format, not to a decision of yours. */
const HIDDEN = new Set(['kind', 'id', 'version', 'interface', 'origin', 'requires', 'cost', 'category', 'lock', 'variant', 'state', 'missing', 'return', 'range', 'restore', 'sequences', 'entry']);
const EXPRESSIONS = new Set(['expr', 'when', 'require']);
const isData = (value: unknown): value is Data => typeof value === 'object' && value !== null && !Array.isArray(value);
const isInstant = (value: unknown) => typeof value === 'string' && /^\d{4}-\d\d-\d\dT/.test(value);
export const nameOf = (path: Path) => path.join('/');

// --- words instead of internal names

const wordKey = (token: string) => `extensions.word.${token}`;
export function spoken(token: string): string {
  if (hasTranslation(wordKey(token))) return t(wordKey(token));
  const text = token.replaceAll('_', ' ');
  return text.charAt(0).toLocaleUpperCase('de') + text.slice(1);
}
/** Why there is no answer: the words of the contract pages, else the reason your own file gives. */
export function reasonText(code: unknown): string {
  const word = String(code ?? 'unknown');
  return hasTranslation(`codes.${word}`) ? t(`codes.${word}`) : spoken(word);
}
export function slug(text: string): string {
  return text.trim().toLocaleLowerCase('de').replaceAll('ä', 'ae').replaceAll('ö', 'oe').replaceAll('ü', 'ue').replaceAll('ß', 'ss').replace(/[^a-z0-9]+/g, '_').replace(/^[^a-z]+|_+$/g, '').slice(0, 64);
}
/** Unchanged words keep their stored name; new words become a new name. */
const tokenFor = (raw: string, known: Iterable<string>) => [...known].find(token => spoken(token).toLocaleLowerCase('de') === raw.trim().toLocaleLowerCase('de')) ?? slug(raw);

/** Every name a formula may use, with one unambiguous label. */
export function scope(document: Data): Map<string, string> {
  const found = new Map<string, string>([['now', t('extensions.scope.now')]]);
  const used = new Set(found.values());
  const add = (name: string, label: string) => {
    if (found.has(name)) return;
    let unique = label;
    for (let number = 2; used.has(unique); number += 1) unique = `${label} ${number}`;
    used.add(unique); found.set(name, unique);
  };
  for (const part of ['inputs', 'settings', 'outputs']) for (const [name, port] of Object.entries((document[part] ?? {}) as Record<string, Port>)) add(name, port.label || spoken(name));
  const steps = isData(document.compute) ? document.compute.steps : isData(document.spec) ? document.spec.steps : undefined;
  for (const name of Object.keys(isData(steps) ? steps : {})) add(name, spoken(name));
  const kept = isData(document.spec) ? document.spec.keep : undefined;
  for (const [name, rule] of Object.entries(isData(kept) ? kept as Record<string, { label?: string }> : {})) add(name, rule.label || spoken(name));
  return found;
}
const QUOTED = /("[^"]*"|'[^']*')/;
export function readFormula(text: string, names: Map<string, string>): string {
  return text.split(QUOTED).map((part, index) => index % 2 ? part : part.replace(/[a-z][a-z0-9_]*/gi, word => names.has(word) ? `[${names.get(word)}]` : word)).join('');
}
/** The names a formula works with, as a person reads them. */
export function usedNames(text: string, names: Map<string, string>): string[] {
  const words = text.split(QUOTED).filter((_, index) => !(index % 2)).join(' ').match(/[a-z][a-z0-9_]*/gi) ?? [];
  return [...new Set(words.flatMap(word => names.get(word) ?? []))];
}
/** An answer sentence names its values in brackets, like a formula; the file keeps its own names. */
export function readSentence(text: string, names: Map<string, string>): string {
  return text.replace(/\{([a-z][a-z0-9_]*)\}/gi, (whole, name: string) => names.has(name) ? `[${names.get(name)}]` : whole);
}
export function writeSentence(text: string, names: Map<string, string>): string {
  const back = new Map([...names].map(([name, label]) => [label.toLocaleLowerCase('de'), name]));
  return text.replace(/\[([^\]]*)\]/g, (whole, label: string) => { const name = back.get(label.trim().toLocaleLowerCase('de')); return name ? `{${name}}` : whole; });
}
export function writeFormula(text: string, names: Map<string, string>): string {
  const back = new Map([...names].map(([name, label]) => [label.toLocaleLowerCase('de'), name]));
  return text.split(QUOTED).map((part, index) => index % 2 ? part : part.replace(/\[([^\]]*)\]/g, (whole, label: string) => back.get(label.trim().toLocaleLowerCase('de')) ?? whole)).join('');
}

// --- schema

function plain(schema: Schema, defs: Record<string, Schema>): { schema: Schema; nullable: boolean } {
  let current = schema; let nullable = false;
  for (;;) {
    if (current.$ref) current = defs[current.$ref.split('/').at(-1)!] ?? {};
    else if (current.anyOf) {
      const rest = current.anyOf.filter(option => option.type !== 'null');
      nullable ||= rest.length < current.anyOf.length;
      if (rest.length !== 1) return { schema: { ...current, anyOf: rest }, nullable };
      current = rest[0]!;
    } else return { schema: current, nullable: nullable || current.type === 'null' };
  }
}

interface Env { document: Data; context: Context; defs: Record<string, Schema>; names: Map<string, string>; tokens: Set<string> }
type Labels = Pick<FieldModel, 'label' | 'help'>;

function labels(key: string): Labels {
  return { label: t(`extensions.spec.${key}.label`), help: t(`extensions.spec.${key}.help`) };
}
const entry = (key: string): Labels => ({ label: spoken(key), help: t('extensions.spec.entry.help') });

const show = (value: unknown): string => typeof value === 'number' ? formatNumber(value) : value === null || value === undefined ? '' : String(value);
/** datetime-local works in local time; the file always keeps UTC. */
export function localInstant(value: unknown): string {
  const date = new Date(String(value ?? ''));
  if (Number.isNaN(date.getTime())) return '';
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 23);
  return local.endsWith('.000') ? local.slice(0, 19) : local;
}

function leaf(path: Path, value: unknown, model: Omit<FieldModel, 'name'>, read?: string, write?: (raw: string) => unknown): Leaf {
  const full = { ...model, name: nameOf(path) };
  const text = read ?? (model.kind === 'instant' ? localInstant(value) : model.kind === 'yesno' ? (typeof value === 'boolean' ? String(value) : '') : show(value));
  return { path, model: full, value: model.kind === 'bool' ? value === true : text, write: raw => write && typeof raw === 'string' ? (raw.trim() ? write(raw) : undefined) : typedValue(full, raw) };
}

const PORT_KIND: Record<string, FieldModel['kind']> = { integer: 'integer', number: 'number', instant: 'instant', boolean: 'yesno', text: 'text' };
/** A value of a declared input, setting or answer. An empty field means "no value". */
export function portLeaf(path: Path, value: unknown, port: Port, nullable = false): Leaf {
  const model = { kind: PORT_KIND[port.type ?? 'text'] ?? 'text', label: port.label, help: port.help, unit: port.unit ?? undefined, minimum: port.minimum ?? undefined, maximum: port.maximum ?? undefined, required: !nullable && port.required !== false };
  const result = leaf(path, value, model);
  // An expected empty text stays an empty text; it is not "no value".
  return nullable ? { ...result, write: raw => result.write(raw) ?? (value === '' ? '' : null) } : result;
}

/** A value that may be a number, a word or yes/no keeps the kind it has. */
function scalarLeaf(path: Path, value: unknown, text: Labels, required: boolean, empty?: null): Leaf {
  if (typeof value === 'boolean') return emptied(leaf(path, value, { ...text, kind: 'yesno', required }), empty);
  if (typeof value === 'number') return emptied(leaf(path, value, { ...text, kind: 'number', required }), empty);
  if (isInstant(value)) return emptied(leaf(path, value, { ...text, kind: 'instant', required }), empty);
  // An empty text that the file names stays an empty text; it is not "no value".
  if (value === '' && empty === null) return emptied(leaf(path, value, { ...text, kind: 'text', required }), '');
  if (typeof value === 'string' && value) return emptied(leaf(path, value, { ...text, kind: 'text', required }), empty);
  return emptied(leaf(path, value, { ...text, kind: 'text', required }, undefined, raw => {
    const yesNo = { [t('field.yes').toLowerCase()]: true, [t('field.no').toLowerCase()]: false }[raw.trim().toLowerCase()];
    return yesNo ?? parseNumber(raw) ?? raw.trim();
  }), empty);
}
const emptied = (item: Leaf, empty?: null | ''): Leaf => empty === undefined ? item : { ...item, write: raw => item.write(raw) ?? empty };

const choices = (values: Iterable<string>, label = spoken): FieldChoice[] => [...values].map(value => ({ value, label: label(value) }));

function formulaLeaf(path: Path, value: unknown, text: Labels, env: Env): Leaf {
  return leaf(path, value, { ...text, kind: 'text', required: true }, readFormula(show(value), env.names), raw => writeFormula(raw, env.names));
}

/** Choices that depend on another part of the same file. */
function dependent(key: string, path: Path, env: Env): FieldChoice[] | undefined {
  const { document, context } = env;
  const parent = at(document, path.slice(0, -1));
  if (key === 'use') return path[0] === 'attach' ? context.tools : context.tools;
  if (key === 'blueprint') return context.blueprints;
  if (key === 'take' && isData(parent)) return Object.entries(context.heads[String(parent.use)]?.outputs ?? {}).map(([value, port]) => ({ value, label: port.label }));
  if (path[0] === 'attach' && (key === 'output' || key === 'input')) return Object.entries((document[key + 's'] ?? {}) as Record<string, Port>).map(([value, port]) => ({ value, label: port.label }));
  if (key === 'after') return choices(((document.tests as Data).cases as Data[]).slice(0, Number(path[2])).map(item => String(item.case)));
  if (path[0] === 'spec' && key === 'wake') return namesOf(env);
  if (path[0] === 'spec' && ['initial', 'from', 'to'].includes(key)) { const states = (document.spec as Data).states; if (Array.isArray(states)) return choices(states as string[]); }
  return undefined;
}
const namesOf = (env: Env): FieldChoice[] => [...env.names].filter(([name]) => name !== 'now').map(([value, label]) => ({ value, label }));
/** A stored choice stays visible even when its list is not loaded yet. */
const withCurrent = (list: FieldChoice[], value: unknown) => typeof value === 'string' && value && !list.some(item => item.value === value) ? [...list, { value, label: spoken(value.split('@')[0]!) }] : list;

function wordList(path: Path, value: unknown, text: Labels, required: boolean, tokens: boolean, env: Env): Leaf {
  const items = Array.isArray(value) ? value.map(String) : [];
  const known = new Set([...items, ...env.tokens]);
  return leaf(path, value, { ...text, kind: 'text', required }, items.map(item => hasTranslation(wordKey(item)) || tokens ? spoken(item) : item).join(', '), raw => raw.split(',').map(part => part.trim()).filter(Boolean).map(part => {
    const same = [...known].find(token => spoken(token).toLocaleLowerCase('de') === part.toLocaleLowerCase('de'));
    return same ?? (tokens ? slug(part) : part);
  }));
}

const LIST_TOKENS = ['unknown', 'unresolved', 'valid', 'held', 'not_applicable', 'healthy', 'suspect', 'unusable', 'press', 'double', 'hold'];

function walk(key: string, raw: Schema, value: unknown, path: Path, required: boolean, env: Env, into: Group): void {
  const { schema, nullable } = plain(raw, env.defs);
  if (schema.const !== undefined || HIDDEN.has(key)) return;
  // Only the pace of a blueprint is a decision; its dates belong to the file.
  if (path[0] === 'schedule' && (env.document.kind !== 'contract_blueprint' || path.length === 2 && !key.endsWith('_s'))) return;
  const text = () => labels(key);
  const optional = !required || nullable;
  if (key === 'with') { into.groups.push(feeds(value, path, env)); return; }
  if (path[0] === 'tests' && ['defaults', 'input', 'settings', 'expect'].includes(key)) { into.groups.push(sampleValues(key, value, path, env)); return; }
  if (key === 'now' || (['default', 'initial'].includes(key) && !schema.type && !schema.anyOf)) {
    const type = String((at(env.document, path.slice(0, -1)) as Data | undefined)?.type ?? 'text');
    // What a tool remembers may start empty, and a remembered list has no field of its own.
    if (key === 'initial') { if (type in PORT_KIND) into.leaves.push(portLeaf(path, value, { ...text(), type, required: false }, true)); return; }
    into.leaves.push(key === 'now' ? leaf(path, value, { ...text(), kind: 'instant', required }) : portLeaf(path, value, { ...text(), type, required: true }, value === ''));
    return;
  }
  if (EXPRESSIONS.has(key)) { into.leaves.push(formulaLeaf(path, value, text(), env)); return; }
  const list = dependent(key, path, env);
  if (list) { into.leaves.push(leaf(path, value, { ...text(), kind: 'choice', choices: withCurrent(list, value), required: !optional })); return; }
  if (schema.enum) { into.leaves.push(leaf(path, value, { ...text(), kind: 'choice', choices: choices(schema.enum), required: !optional })); return; }
  if (schema.anyOf) { into.leaves.push(scalarLeaf(path, value, text(), !optional)); return; }
  if (schema.type === 'string') {
    if (path[0] === 'text') { into.leaves.push(leaf(path, value, { ...text(), kind: 'text', required: !optional }, readSentence(show(value), env.names), word => writeSentence(word, env.names))); return; }
    if (schema.pattern) into.leaves.push(leaf(path, value, { ...text(), kind: 'text', required: !optional }, value ? spoken(String(value)) : '', word => tokenFor(word, [String(value ?? ''), ...env.tokens].filter(Boolean))));
    else into.leaves.push(leaf(path, value, { ...text(), kind: 'text', required: !optional }));
    return;
  }
  if (schema.type === 'boolean') { into.leaves.push(leaf(path, value, { ...text(), kind: 'yesno', required: !optional })); return; }
  if (schema.type === 'integer' || schema.type === 'number') {
    into.leaves.push(leaf(path, value, { ...text(), kind: schema.type, required: !optional, minimum: schema.minimum, maximum: schema.maximum, exclusiveMinimum: schema.exclusiveMinimum, unit: key.endsWith('_s') || key === 'seconds' ? t('extensions.unit.seconds') : undefined }));
    return;
  }
  if (schema.type === 'array' && schema.items) { arrays(key, schema.items, value, path, optional, env, into); return; }
  if (schema.type === 'object') {
    if (schema.properties) { into.groups.push(object(text().label, text().help, schema, value, path, env)); return; }
    if (isData(schema.additionalProperties)) { into.groups.push(mapping(key, schema.additionalProperties, value, path, env)); return; }
    into.groups.push(sampleValues(key, value, path, env)); return;
  }
  throw new Error('unknown_field_type');
}

function object(title: string, help: string | undefined, schema: Schema, value: unknown, path: Path, env: Env): Group {
  const group: Group = { path, title, help, leaves: [], groups: [] };
  const content = isData(value) ? value : {};
  for (const [key, child] of Object.entries(schema.properties ?? {})) walk(key, child, content[key], [...path, key], schema.required?.includes(key) ?? false, env, group);
  return group;
}

/** The smallest content a new row needs; required fields stay empty and get asked for. */
function blank(raw: Schema, defs: Record<string, Schema>): unknown {
  const { schema } = plain(raw, defs);
  if (schema.const !== undefined) return schema.const;
  if (schema.type === 'object') return Object.fromEntries((schema.required ?? []).map(key => [key, blank(schema.properties?.[key] ?? {}, defs)]).filter(([, value]) => value !== undefined));
  if (schema.type === 'array') return [];
  return undefined;
}

function titleOf(value: unknown, fallback: string): string {
  if (!isData(value)) return fallback;
  if (typeof value.label === 'string' && value.label) return value.label;
  if (typeof value.from === 'string' && typeof value.to === 'string') return `${spoken(value.from)} → ${spoken(value.to)}`;
  for (const key of ['case', 'name', 'key', 'otherwise', 'id']) if (typeof value[key] === 'string' && value[key]) return spoken(value[key]);
  return typeof value.use === 'string' ? spoken(value.use.split('@')[0]!) : fallback;
}

function arrays(key: string, raw: Schema, value: unknown, path: Path, optional: boolean, env: Env, into: Group): void {
  const { schema } = plain(raw, env.defs);
  const items = Array.isArray(value) ? value : [];
  const text = labels(key);
  if (schema.enum) {
    // A list of known words: one yes/no per word instead of free text.
    into.groups.push({ path, title: text.label, help: text.help, groups: [], leaves: schema.enum.map(option => ({ path, model: { name: nameOf([...path, option]), kind: 'bool' as const, label: spoken(option), help: text.help }, value: items.includes(option), write: chosen => schema.enum!.filter(item => item === option ? chosen === true : items.includes(item)) })) });
    return;
  }
  if (schema.type === 'string') { into.leaves.push(wordList(path, value, text, !optional, schema.pattern !== undefined, env)); return; }
  const rows: Group = { path, title: text.label, help: text.help, leaves: [], groups: [], add: { label: t('extensions.row.add', { name: text.label }), path: [...path, items.length], make: () => schema.type === 'array' ? [] : key === 'cases' ? newCase(env.document) : blank(schema, env.defs) } };
  items.forEach((item, index) => {
    const position = [...path, index];
    const fallback = t('extensions.row.number', { number: index + 1 });
    if (schema.type === 'array') rows.groups.push({ path: position, title: Array.isArray(item) && item.length ? item.map(show).join(' → ') : fallback, remove: position, groups: [], leaves: ['point_x', 'point_y'].map((name, part) => leaf([...position, part], (item as unknown[])[part], { ...labels(name), kind: 'number', required: true })) });
    else rows.groups.push({ ...object(titleOf(item, fallback), undefined, schema, item, position, env), remove: position });
  });
  into.groups.push(rows);
}

/** Named entries: ports, steps, roles, weights. */
function mapping(key: string, raw: Schema, value: unknown, path: Path, env: Env): Group {
  const { schema } = plain(raw, env.defs);
  const text = labels(key);
  const content = isData(value) ? value : {};
  const complex = schema.type === 'object' || (key === 'steps' && schema.anyOf !== undefined);
  const group: Group = { path, title: text.label, help: text.help, leaves: [], groups: [] };
  // A tool step names its own settings; other lists are yours to extend.
  const head = key === 'settings' && path.length > 1 ? env.context.heads[String((at(env.document, path.slice(0, -1)) as Data).use ?? '')] : undefined;
  for (const [name, item] of Object.entries(content)) {
    const position = [...path, name];
    if (complex) {
      const chosen = schema.anyOf ? plain(schema.anyOf.find(option => (plain(option, env.defs).schema.properties ?? {})[isData(item) && 'use' in item ? 'use' : 'expr'] !== undefined) ?? {}, env.defs).schema : schema;
      group.groups.push({ ...object(env.names.get(name) && key !== 'roles' ? env.names.get(name)! : titleOf(item, spoken(name)), undefined, chosen, item, position, env), remove: position });
    } else if (key === 'steps') group.leaves.push(formulaLeaf(position, item, { label: env.names.get(name) ?? spoken(name), help: t('extensions.spec.expr.help') }, env));
    else if (head?.settings[name]) group.leaves.push(portLeaf(position, item, head.settings[name]));
    else if (key === 'remember') group.leaves.push(leaf(position, item, { label: env.names.get(name) ?? spoken(name), help: text.help, kind: 'choice', required: true, choices: withCurrent(namesOf(env), item) }));
    else group.leaves.push(schema.type === 'boolean' ? leaf(position, item, { ...entry(name), kind: 'yesno', required: true }) : schema.type === 'number' ? leaf(position, item, { ...entry(name), kind: 'number', required: true }) : scalarLeaf(position, item, entry(name), true));
  }
  if (!complex) group.drop = Object.keys(content).map(name => ({ label: env.names.get(name) ?? spoken(name), path: [...path, name] }));
  if (head) { const open = Object.entries(head.settings).filter(([name]) => !(name in content)); if (open.length) group.add = { label: t('extensions.row.value'), path, choices: open.map(([name, port]) => ({ value: name, label: port.label })), make: name => head.settings[name!]?.default }; }
  else group.add = { label: t('extensions.row.add', { name: text.label }), path, named: true, ...(complex && key === 'steps' ? { tools: env.context.tools } : {}), make: (name, tool) => tool ? { use: tool, take: '', with: {} } : complex ? newEntry(key, schema, name ?? '', env) : schema.type === 'boolean' ? true : '' };
  return group;
}
function newEntry(key: string, schema: Schema, name: string, env: Env): unknown {
  if (key === 'steps') return { expr: '' };
  const made = blank(schema, env.defs) as Data;
  return { ...made, label: name, ...(key === 'inputs' && schema.properties?.required ? { required: true, quality: 'valid' } : {}) };
}
function newCase(document: Data): Data {
  const cases = ((document.tests as Data).cases as Data[]);
  const first = cases[0] ?? {};
  let number = cases.length + 1;
  while (cases.some(item => item.case === `example_${number}`)) number += 1;
  return { case: `example_${number}`, ...(first.now ? { now: first.now } : {}), ...(isData(first.input) ? { input: first.input } : {}), expect: { status: 'valid' } };
}

/** Which of your values a tool step reads. */
function feeds(value: unknown, path: Path, env: Env): Group {
  const text = labels('with');
  const step = at(env.document, path.slice(0, -1)) as Data;
  const head = env.context.heads[String(step.use)];
  const ports: Record<string, Port> = { ...head?.settings, ...head?.inputs };
  const own = [...env.names].filter(([name]) => name !== path.at(-2)).map(([item, label]) => ({ value: item, label }));
  const pick = (position: Path, current: unknown, label: Labels): Leaf => leaf(position, current, { ...label, kind: 'choice', choices: withCurrent(own, current), required: true });
  const group: Group = { path, title: text.label, help: text.help, leaves: [], groups: [] };
  const content = isData(value) ? value : {};
  for (const [name, feed] of Object.entries(content)) {
    const label = ports[name] ? { label: ports[name].label, help: ports[name].help } : { label: spoken(name), help: text.help };
    const position = [...path, name];
    if (Array.isArray(feed)) group.groups.push({ path: position, title: label.label, help: label.help, groups: [], leaves: feed.map((item, index) => pick([...position, index], item, { label: t('extensions.row.number', { number: index + 1 }), help: label.help })), add: { label: t('extensions.row.value'), path: [...position, feed.length], choices: own, make: item => item }, drop: feed.map((item, index) => ({ label: env.names.get(String(item)) ?? spoken(String(item)), path: [...position, index] })) });
    else if (isData(feed)) group.groups.push({ path: position, title: label.label, help: label.help, groups: [], leaves: Object.entries(feed).map(([part, item]) => pick([...position, part], item, { label: spoken(part), help: label.help })) });
    else group.leaves.push(pick(position, feed, label));
  }
  const fixed = isData(step.settings) ? step.settings : {};
  const open = Object.entries(ports).filter(([name]) => !(name in content) && !(name in fixed));
  if (open.length) group.add = { label: t('extensions.row.value'), path, choices: open.map(([name, port]) => ({ value: name, label: port.label })), make: name => emptyFeed(env.context.heads[String(step.use)]!, name!) };
  return group;
}
function sampleOf(cases: Data[] | undefined, name: string): unknown {
  return (cases ?? []).map(item => isData(item.input) ? item.input[name] : undefined).find(value => value !== undefined && value !== null);
}
function emptyFeed(head: ToolHead, name: string): unknown {
  const type = head.inputs[name]?.type;
  if (type === 'list') return [];
  const sample = sampleOf(head.tests?.cases, name);
  return type === 'object' && isData(sample) ? Object.fromEntries(Object.keys(sample).map(key => [key, ''])) : '';
}
/** A replaced tool keeps every assignment it still understands. */
export function swapTool(step: Data, use: string, head: ToolHead): Data {
  const before = isData(step.with) ? step.with : {};
  const outputs = Object.keys(head.outputs);
  const fed = Object.keys(head.settings).filter(name => typeof before[name] === 'string');
  return {
    use, take: outputs.includes(String(step.take)) ? step.take : outputs[0],
    with: Object.fromEntries(Object.entries(head.inputs).filter(([name, port]) => name in before || port.required !== false).map(([name]) => [name, before[name] ?? emptyFeed(head, name)] as const).concat(fed.map(name => [name, before[name]] as const))),
    ...(Object.keys(head.settings).length ? { settings: Object.fromEntries(Object.entries(isData(step.settings) ? step.settings : {}).filter(([name]) => name in head.settings)) } : {}),
  };
}

// --- example values: their shape comes from the ports and from existing examples

const EXPECTED: Record<string, () => Port> = {
  status: () => ({ ...labels('status') }), reason: () => ({ ...labels('reason') }), path: () => ({ ...labels('path') }), next_due: () => ({ type: 'instant', ...labels('next_due') }),
};
const STATUSES = ['valid', 'held', 'unknown', 'unresolved', 'not_applicable'];

function sampleValues(key: string, value: unknown, path: Path, env: Env): Group {
  const ports = (key === 'expect' ? env.document.outputs : key === 'settings' ? env.document.settings : env.document.inputs) as Record<string, Port>;
  const group = values(labels(key), value, path, ports ?? {}, env);
  const content = isData(value) ? value : {};
  const possible = [...Object.entries(ports ?? {}), ...(key === 'expect' ? Object.entries(EXPECTED).map(([name, port]) => [name, port()] as const) : [])];
  const open = possible.filter(([name]) => !(name in content));
  if (open.length) group.add = { label: t('extensions.row.value'), path, choices: open.map(([name, port]) => ({ value: name, label: port.label })), make: name => sampleFor(name!, ports[name!], env) };
  group.drop = Object.keys(content).filter(name => name !== 'status').map(name => ({ label: ports[name]?.label ?? EXPECTED[name]?.().label ?? spoken(name), path: [...path, name] }));
  return group;
}
function sampleFor(name: string, port: Port | undefined, env: Env): unknown {
  const tests = env.document.tests as { cases?: Data[]; defaults?: Data } | undefined;
  const found = tests?.defaults?.[name] ?? sampleOf(tests?.cases, name);
  if (found !== undefined && found !== null) return found;
  return port?.type === 'list' ? [] : port?.type === 'object' ? {} : null;
}
/** Free values under known names: scalars as fields, lists and groups nested. */
export function values(text: Labels, value: unknown, path: Path, ports: Record<string, Port>, env: Env): Group {
  const group: Group = { path, title: text.label, help: text.help, leaves: [], groups: [] };
  for (const [name, item] of Object.entries(isData(value) ? value : {})) {
    const position = [...path, name];
    const port = ports[name] ?? EXPECTED[name]?.();
    const label: Labels = port ? { label: port.label, help: port.help } : entry(name);
    if (Array.isArray(item)) {
      const scalar = item.length > 0 && item.every(part => !isData(part) && !Array.isArray(part));
      if (scalar && item.every(part => typeof part === 'string')) { group.leaves.push(wordList(position, item, label, false, false, env)); continue; }
      const pattern = item.find(isData) ?? (sampleFor(name, port, env) as unknown[] | undefined)?.[0];
      group.groups.push({ path: position, title: label.label, help: label.help,
        leaves: item.flatMap((part, index) => isData(part) ? [] : [scalarLeaf([...position, index], part, { label: t('extensions.row.number', { number: index + 1 }), help: label.help }, false, null)]),
        groups: item.flatMap((part, index) => isData(part) ? [{ ...values({ label: titleOf(part, t('extensions.row.number', { number: index + 1 })), help: '' }, part, [...position, index], {}, env), remove: [...position, index] }] : []),
        ...(pattern !== undefined ? { add: { label: t('extensions.row.add', { name: label.label }), path: [...position, item.length], make: () => pattern } } : {}) });
    } else if (isData(item)) group.groups.push(values(label, item, position, {}, env));
    else if (name === 'status') group.leaves.push(leaf(position, item, { ...label, kind: 'choice', required: true, choices: choices(STATUSES) }));
    else if (name === 'reason' || name === 'path') group.leaves.push(leaf(position, item, { ...label, kind: 'text' }, item ? spoken(String(item)) : '', raw => tokenFor(raw, [String(item ?? ''), ...env.tokens].filter(Boolean))));
    else if (port?.type && port.type in PORT_KIND) group.leaves.push(portLeaf(position, item, port, true));
    else group.leaves.push(scalarLeaf(position, item, label, false, null));
  }
  return group;
}

// --- the whole file

function environment(document: Data, schema: Schema, context: Context): Env {
  const tokens = new Set(LIST_TOKENS);
  const collect = (value: unknown): void => { if (Array.isArray(value)) value.forEach(collect); else if (isData(value)) for (const [key, item] of Object.entries(value)) { if (['otherwise', 'reason', 'case', 'cause', 'code', 'path'].includes(key) && typeof item === 'string') tokens.add(item); collect(item); } };
  collect(document);
  return { document, context, defs: schema.$defs ?? {}, names: scope(document), tokens };
}

/** Texts, inputs, settings, answers, rules and examples, in the order of a story. */
export function sections(document: Data, schema: Schema, context: Context): Group[] {
  const env = environment(document, schema, context);
  const found: Group[] = [];
  for (const key of ['text', 'inputs', 'settings', 'outputs', 'spec', 'compute', 'schedule', 'attach', 'tests']) {
    const child = schema.properties?.[key];
    if (!child) continue;
    const holder: Group = { path: [], title: '', leaves: [], groups: [] };
    walk(key, child, document[key], [key], true, env, holder);
    found.push(...holder.groups.filter(group => key !== 'attach' || group.groups.length > 0));
  }
  return found;
}

/** The mask to try something out: inputs, settings and the moment. */
export function trial(document: Data, schema: Schema, content: Data): Group[] {
  const env = environment(document, schema, { tools: [], blueprints: [], heads: {} });
  const inputs = values({ label: t('extensions.try.inputs'), help: t('extensions.try.inputs.help') }, content.inputs, ['inputs'], document.inputs as Record<string, Port>, env);
  const settings = document.settings as Record<string, Port>;
  const moment: Group = { path: [], title: t('extensions.try.moment'), groups: [], leaves: [
    ...Object.entries(settings).map(([name, port]) => portLeaf(['settings', name], (content.settings as Data)[name], port)),
    leaf(['now'], content.now, { ...labels('now'), kind: 'instant', required: true }),
  ] };
  return [inputs, moment];
}
/** The first example as a start, so that nobody begins with an empty mask. */
export function firstTrial(document: Data, now: string): Data {
  const tests = document.tests as { defaults?: Data; cases?: Data[] } | undefined;
  const example = tests?.cases?.find(item => isData(item.expect) && item.expect.status === 'valid' && !item.after) ?? tests?.cases?.[0];
  return trialFrom(document, example, now);
}
export function trialFrom(document: Data, example: Data | undefined, now: string): Data {
  const tests = document.tests as { defaults?: Data } | undefined;
  const known = { ...tests?.defaults, ...(isData(example?.input) ? example.input : {}) } as Data;
  const env = { document } as Env;
  return {
    inputs: Object.fromEntries(Object.entries(document.inputs as Record<string, Port>).map(([name, port]) => [name, name in known ? known[name] : sampleFor(name, port, env)]).filter(([name, value]) => value !== null || (document.inputs as Record<string, Port>)[name as string]?.required !== false || name as string in known)),
    settings: Object.fromEntries(Object.entries(document.settings as Record<string, Port>).map(([name, port]) => [name, port.default ?? null])),
    now: example?.now ?? now,
  };
}

export function leavesOf(groups: Group[]): Leaf[] {
  return groups.flatMap(group => [...group.leaves, ...leavesOf(group.groups)]);
}
export function findProblems(groups: Group[], raw: Record<string, FieldValue>): FieldErrors {
  const errors: FieldErrors = {};
  for (const { model, value } of leavesOf(groups)) { const found = validateField(model, raw[model.name] ?? value); if (found.length) errors[model.name] = found; }
  return errors;
}

export function at(document: unknown, path: Path): unknown {
  return path.reduce<unknown>((value, key) => Array.isArray(value) ? value[Number(key)] : isData(value) ? value[key] : undefined, document);
}
/** Immutable change; `undefined` removes a key or a row. */
export function put(document: unknown, path: Path, value: unknown): unknown {
  if (!path.length) return value;
  const [key, ...rest] = path;
  const next = rest.length ? put(at(document, [key!]) ?? (typeof rest[0] === 'number' ? [] : {}), rest, value) : value;
  if (Array.isArray(document)) return next === undefined ? document.filter((_, index) => index !== Number(key)) : Object.assign([...document], { [Number(key)]: next });
  const copy = { ...(isData(document) ? document : {}) };
  if (next === undefined) delete copy[String(key)]; else copy[String(key)] = next;
  return copy;
}

/** Keeps the parts of a file together that belong to each other after a change of its structure. */
export function restructure(document: Data, path: Path, value: unknown): Data {
  const removedCase = value === undefined && path[0] === 'tests' && path[1] === 'cases' && path.length === 3 ? String((at(document, path) as Data).case) : undefined;
  let next = put(document, path, value) as Data;
  if (path[0] === 'outputs' && path.length === 2 && isData(next.compute)) {
    const name = String(path[1]);
    next = put(next, ['compute', 'return'], Object.keys(next.outputs as Data)) as Data;
    if (value !== undefined && at(next, ['compute', 'steps', name]) === undefined) next = put(next, ['compute', 'steps', name], { expr: '' }) as Data;
  }
  if (removedCase !== undefined) {
    const tests = next.tests as Data;
    const cases = (tests.cases as Data[]).map(item => item.after === removedCase ? put(item, ['after'], undefined) : item);
    const runs = Array.isArray(tests.sequences) ? (tests.sequences as Data[]).map(item => ({ ...item, run: (item.run as string[]).filter(name => name !== removedCase) })).filter(item => item.run.length > 1) : undefined;
    next = { ...next, tests: { ...tests, cases, ...(runs ? { sequences: runs } : {}) } };
  }
  return next;
}
export function freeKey(document: Data, path: Path, words: string): string {
  const taken = at(document, path); const base = slug(words) || 'eintrag';
  let key = base;
  for (let number = 2; isData(taken) && key in taken; number += 1) key = `${base}_${number}`;
  return key;
}
