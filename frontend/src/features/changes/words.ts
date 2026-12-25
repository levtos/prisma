import { readableName } from '@/features/ask/shipped';
import { hasTranslation, t } from '@/i18n';
import { typeKey, type TypeEntry } from '@/features/authoring/catalog';
import { asArray, asObject, str } from '@/features/authoring/model';
import { resolveRef } from '@/features/authoring/usage';
import { parameterText } from '@/features/contracts/ContractParameters';
import { contractTitle } from '@/features/contracts/presentation';
import { fieldLabel } from '@/i18n/codes';
import { deepEqual, isObject, type Json, type JsonObject } from '@/lib/json';
import type { RevisionRow } from '@/lib/types';
import { durationText } from '@/lib/duration';
import { clockOf, daysAgo } from '@/lib/when';
import { sourceHref } from '@/features/authoring/ObjectReadLinks';

/** What differs between two whole states, one sentence per thing, for people who do not know the model. */
export interface ChangeLine { key: string; title: string; sub: string; to?: string; kind: 'added' | 'removed' | 'changed' }

const byId = (config: JsonObject, list: string, id: string) => new Map(asArray(config[list]).filter(isObject).map(row => [str(row[id]), row]));
const contractPage = (id: string) => `/contracts/view/${encodeURIComponent(id)}`;

/** The name a person gave a source; never its ID. */
export function sourceName(config: JsonObject, id: string): string {
  const source = byId(config, 'sources', 'source_id').get(id);
  return readableName(str(source?.display_name) || str(byId(config, 'bindings', 'source_id').get(id)?.display_name)) || t('ux.changes.source');
}
export const contractName = (config: JsonObject | null | undefined, id: string): string => contractTitle(byId(config ?? {}, 'contracts', 'contract_id').get(id), t('ux.changes.contract'));
function refName(config: JsonObject, ref: string): string {
  const target = resolveRef(ref, config);
  if (target?.kind === 'contract') return contractTitle(byId(config, 'contracts', 'contract_id').get(target.id), t('ux.changes.contract'));
  return target?.kind === 'source' ? sourceName(config, target.id) : t('ux.changes.source');
}

function contractSentences(old: JsonObject, next: JsonObject, before: JsonObject, after: JsonObject, types: TypeEntry[]): string[] {
  const parts: string[] = [];
  if (old.display_name !== next.display_name) parts.push(t('ux.changes.renamed', { name: contractTitle(next, str(next.contract_id)) }));
  if ((old.enabled !== false) !== (next.enabled !== false)) parts.push(t(next.enabled !== false ? 'ux.changes.on' : 'ux.changes.off'));
  const entry = types.find(type => type.key === typeKey(str(next.type_id), Number(next.type_version)));
  const was = asObject(old.parameters); const now = asObject(next.parameters);
  for (const name of new Set([...Object.keys(was), ...Object.keys(now)])) {
    if (deepEqual(was[name], now[name])) continue;
    const a = parameterText(asObject(entry?.parameterSchema), name, was[name]); const b = parameterText(asObject(entry?.parameterSchema), name, now[name]);
    parts.push(a.text === b.text ? t('ux.changes.paramChanged', { label: b.label }) : t('ux.changes.param', { label: b.label, before: a.text, after: b.text }));
  }
  const refs = (row: JsonObject) => new Map(asArray(row.inputs).filter(isObject).map(input => [str(input.name), str(input.ref)]));
  const from = refs(old); const to = refs(next);
  for (const name of new Set([...from.keys(), ...to.keys()])) {
    const a = from.get(name); const b = to.get(name);
    if (a === b) continue;
    const label = fieldLabel(name);
    parts.push(a === undefined ? t('ux.changes.connected', { label, name: refName(after, b!) })
      : b === undefined ? t('ux.changes.disconnected', { label, name: refName(before, a) })
        : t('ux.changes.reconnected', { label, before: refName(before, a), after: refName(after, b) }));
  }
  if (!deepEqual(old.hold_s ?? null, next.hold_s ?? null)) {
    const span = (value: unknown) => typeof value === 'number' ? durationText(value) : t('ux.hold.none');
    parts.push(t('ux.changes.hold', { before: span(old.hold_s), after: span(next.hold_s) }));
  }
  const known = ['display_name', 'enabled', 'parameters', 'inputs', 'hold_s'];
  if (!parts.length || [...new Set([...Object.keys(old), ...Object.keys(next)])].some(key => !known.includes(key) && !deepEqual(old[key], next[key]))) parts.push(t('ux.changes.other'));
  return parts;
}

export function changeLines(before: JsonObject, after: JsonObject, types: TypeEntry[]): ChangeLine[] {
  const lines: ChangeLine[] = [];
  const contracts = [byId(before, 'contracts', 'contract_id'), byId(after, 'contracts', 'contract_id')] as const;
  for (const id of new Set([...contracts[1].keys(), ...contracts[0].keys()])) {
    const old = contracts[0].get(id); const next = contracts[1].get(id);
    if (old && next && deepEqual(old, next)) continue;
    const title = contractTitle(old ?? next, id); const key = `contract:${id}`;
    if (!old) lines.push({ key, title, sub: t('ux.changes.added'), to: contractPage(id), kind: 'added' });
    else if (!next) lines.push({ key, title, sub: t('ux.changes.removed'), kind: 'removed' });
    else lines.push({ key, title, sub: contractSentences(old, next, before, after, types).join(' · '), to: contractPage(id), kind: 'changed' });
  }
  const sources = [byId(before, 'sources', 'source_id'), byId(after, 'sources', 'source_id')] as const;
  const bindings = [byId(before, 'bindings', 'source_id'), byId(after, 'bindings', 'source_id')] as const;
  for (const id of new Set([...sources[1].keys(), ...sources[0].keys()])) {
    const old = sources[0].get(id); const next = sources[1].get(id); const key = `source:${id}`;
    if (old && next && deepEqual(old, next) && deepEqual(bindings[0].get(id), bindings[1].get(id))) continue;
    const title = sourceName(next ? after : before, id);
    if (!old) lines.push({ key, title, sub: t('ux.changes.added'), to: sourceHref(id), kind: 'added' });
    else if (!next) lines.push({ key, title, sub: t('ux.changes.removed'), kind: 'removed' });
    else lines.push({ key, title, sub: old.display_name !== next.display_name ? t('ux.changes.renamed', { name: title }) : t('ux.changes.connection'), to: sourceHref(id), kind: 'changed' });
  }
  const rest = [...new Set([...Object.keys(before), ...Object.keys(after)])].filter(key => !['contracts', 'sources', 'bindings', 'dependencies'].includes(key) && !deepEqual(before[key], after[key]));
  if (rest.length || !lines.length && !deepEqual(before.dependencies, after.dependencies)) lines.push({ key: 'rest', title: t('ux.changes.rest'), sub: t('ux.changes.restSub'), kind: 'changed' });
  return lines;
}

/** One object a file carries differently: what it is called and, where it can be said plainly, what differs. */
export function objectDifference(key: string, current: JsonObject, file: JsonObject, types: TypeEntry[]): { name: string; text: string } {
  const at = key.indexOf(':'); const group = key.slice(0, at); const id = key.slice(at + 1);
  if (group === 'contracts') {
    const old = byId(current, 'contracts', 'contract_id').get(id); const next = byId(file, 'contracts', 'contract_id').get(id);
    const sentences = old && next ? contractSentences(old, next, current, file, types).filter(sentence => sentence !== t('ux.changes.other')) : [];
    return { name: old || next ? contractTitle(next ?? old, t('ux.changes.contract')) : '', text: sentences.join(' · ') };
  }
  if (group === 'sources' || group === 'bindings') {
    const list = [file, current].find(config => byId(config, 'sources', 'source_id').has(id) || byId(config, 'bindings', 'source_id').has(id));
    return { name: list ? sourceName(list, id) : '', text: '' };
  }
  const [plain, version] = id.split('@');
  const row = asArray(file[group]).filter(isObject).find(item => Object.values(item).some(value => value === plain) && (!version || String(item.type_version) === version));
  return { name: str(row?.display_name), text: '' };
}

/** One line for a whole state in a list: "Fenster hinzugefügt", "Wartezeit und 2 weitere geändert". */
export function changeSummary(lines: ChangeLine[]): string {
  const [first] = lines;
  if (!first) return t('ux.changes.nothing');
  if (lines.length > 1) return t(lines.length === 2 ? 'ux.changes.summaryMoreOne' : 'ux.changes.summaryMore', { name: first.title, count: lines.length - 1 });
  return t(`ux.changes.summary.${first.kind}`, { name: first.title });
}

/** What one adopted state brought, compared with the one before it. */
export function stateSummary(row: RevisionRow, before: RevisionRow | undefined, types: TypeEntry[]): string {
  const lines = before ? changeLines(before.config, row.config, types) : [];
  if (row.entries && lines.every(line => line.key === 'rest')) return t(row.entries === 1 ? 'ux.changes.entriesOne' : 'ux.changes.entries', { count: row.entries });
  if (before && !lines.length && isObject(row.actor) && row.actor.kind === 'extension') return t('ux.changes.toolsOnly');
  return before ? changeSummary(lines) : t('ux.changes.versions.firstState');
}

/** Who did it, in words: never a role or an access type. */
export function authorText(actor: Json | undefined): string {
  if (!isObject(actor)) return t('ux.changes.author.unknown');
  const kind = String(actor.kind);
  return t(`ux.changes.author.${['ingress', 'token', 'extension', 'internal'].includes(kind) ? kind : 'unknown'}`);
}

/** What was done, for the log. An operation without its own word is still a change somebody made. */
export const operationText = (code: unknown): string => t(hasTranslation(`ux.log.what.${String(code)}`) ? `ux.log.what.${String(code)}` : 'ux.log.what.other');

const dayAndMonth = new Intl.DateTimeFormat('de-DE', { timeZone: 'Europe/Berlin', day: 'numeric', month: 'long' });
/** A stored state is named by its moment: "Heute um 08:05 Uhr", "20. Dezember um 17:00 Uhr". */
export function stateTime(value: string | undefined, now: number): string {
  const moment = Date.parse(value ?? '');
  if (!Number.isFinite(moment)) return t('alpha7.time.unknown');
  const distance = daysAgo(moment, now);
  return t(`ux.changes.time.${distance === 0 ? 'today' : distance === 1 ? 'yesterday' : 'date'}`, { time: clockOf(moment), day: dayAndMonth.format(moment) });
}
/** A moment in the middle of a sentence: „gestern um 18:00 Uhr“, not „Gestern“. */
export const inSentence = (time: string) => time.charAt(0).toLowerCase() + time.slice(1);
/** After "auf dem Stand": "von heute", "von gestern", "vom 20. Dezember". */
export function stateDay(value: string | undefined, now: number): string {
  const moment = Date.parse(value ?? '');
  if (!Number.isFinite(moment)) return t('ux.changes.day.unknown');
  const distance = daysAgo(moment, now);
  return t(`ux.changes.day.${distance === 0 ? 'today' : distance === 1 ? 'yesterday' : 'date'}`, { day: dayAndMonth.format(moment) });
}
