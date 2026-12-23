import { hasTranslation, t } from '@/i18n';
import { codeLabel, fieldLabel } from '@/i18n/codes';
import { durationText } from '@/lib/duration';
import { deepEqual, isObject, type JsonObject } from '@/lib/json';

/** Only the differences between two saved states, each in one readable line. */
export interface FieldChange { field: string; before: unknown; after: unknown }
export interface ChangeLine { label: string; text: string }
export type NameOf = (reference: string) => string;

export function changedFields(before: object, after: object): FieldChange[] {
  const left = before as Record<string, unknown>; const right = after as Record<string, unknown>;
  return [...new Set([...Object.keys(left), ...Object.keys(right)])]
    .filter(field => !deepEqual(left[field], right[field]))
    .map(field => ({ field, before: left[field], after: right[field] }));
}

/** A unit in brackets is not part of the name; the value carries it. */
const labelOf = (field: string) => field === 'display_name' ? t('ux.save.name') : fieldLabel(field).replace(/\s*\([^)]*\)$/, '');
const missing = (value: unknown) => value === null || value === undefined || value === '';
const FREE_TEXT = /(name|label|title|pattern|titles|description)$/;
const DAYS = ['0', '1', '2', '3', '4', '5', '6'];

function valueText(field: string, value: unknown): string {
  if (missing(value)) return t('ux.diff.nothing');
  if (typeof value === 'boolean') return t(field === 'enabled' ? value ? 'ux.diff.on' : 'ux.diff.off' : value ? 'ux.ask.yes' : 'ux.ask.no');
  if (typeof value === 'number') {
    if (field === 'weekdays' && DAYS.includes(String(value))) return t(`ux.weekday.${value}`);
    if (/(_minutes|_min)$/.test(field)) return durationText(value * 60);
    if (/(_s|_seconds)$/.test(field)) return value > 0 && value < 60 ? t('a2.parameters.seconds', { value }) : durationText(value);
    return new Intl.NumberFormat('de-DE', { maximumFractionDigits: 6, useGrouping: false }).format(value);
  }
  if (typeof value !== 'string') return t('ux.diff.adjusted');
  if (/^\d{2}:\d{2}$/.test(value)) return t('ux.time.clock', { time: value });
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value.split('-').reverse().join('.');
  return !FREE_TEXT.test(field) && hasTranslation(`codes.${value}`) ? codeLabel(value) : value;
}

const keyOf = (item: unknown): string | null => {
  if (!isObject(item)) return null;
  const key = item.id ?? item.name ?? item.key;
  return typeof key === 'string' && key ? key : null;
};
const isLink = (item: unknown): item is JsonObject => isObject(item) && typeof item.name === 'string' && typeof item.ref === 'string';
const titleOf = (item: unknown, field: string): string => {
  if (!isObject(item)) return valueText(field, item);
  if (isLink(item)) return labelOf(String(item.name));
  const name = ['display_name', 'label', 'name', 'title'].map(key => item[key]).find(value => typeof value === 'string' && value);
  return name ? String(name) : t('ux.diff.entry');
};
const under = (parent: string, line: ChangeLine): ChangeLine => ({ ...line, label: parent ? t('ux.diff.within', { outer: parent, inner: line.label }) : line.label });

function listLines(field: string, before: unknown[], after: unknown[], name: NameOf): ChangeLine[] {
  if (![...before, ...after].every(item => keyOf(item) !== null)) {
    if (![...before, ...after].some(isObject)) {
      const text = (items: unknown[]) => items.length ? items.map(item => valueText(field, item)).join(', ') : t('ux.diff.nothing');
      return [{ label: labelOf(field), text: t('ux.diff.fromTo', { before: text(before), after: text(after) }) }];
    }
    return [
      ...after.filter(item => !before.some(entry => deepEqual(entry, item))).map(item => ({ label: titleOf(item, field), text: t('ux.diff.new') })),
      ...before.filter(item => !after.some(entry => deepEqual(entry, item))).map(item => ({ label: titleOf(item, field), text: t('ux.diff.gone') })),
    ];
  }
  const lines: ChangeLine[] = [];
  for (const item of after) {
    const old = before.find(entry => keyOf(entry) === keyOf(item));
    if (isLink(item)) {
      if (!old) lines.push({ label: t('diff.list.link', { name: titleOf(item, field), target: name(String(item.ref)) }), text: t('ux.diff.linked') });
      else if (isLink(old) && old.ref !== item.ref) lines.push({ label: titleOf(item, field), text: t('ux.diff.fromTo', { before: name(String(old.ref)), after: name(String(item.ref)) }) });
    } else if (!old) lines.push({ label: titleOf(item, field), text: t('ux.diff.new') });
    else if (!deepEqual(old, item)) lines.push(...changeLines(changedFields(old as object, item as object), name).map(line => under(titleOf(item, field), line)));
  }
  for (const item of before) if (!after.some(entry => keyOf(entry) === keyOf(item))) lines.push({ label: titleOf(item, field), text: t(isLink(item) ? 'ux.diff.unlinked' : 'ux.diff.gone') });
  const kept = (items: unknown[], other: unknown[]) => items.map(keyOf).filter(key => other.some(entry => keyOf(entry) === key));
  if (!isLink(after[0]) && !deepEqual(kept(before, after), kept(after, before))) lines.push({ label: t('ux.diff.order'), text: after.map(item => titleOf(item, field)).join(', ') });
  return lines;
}

export function changeLines(changes: FieldChange[], name: NameOf = reference => reference, within?: string): ChangeLine[] {
  return changes.flatMap(({ field, before, after }) => {
    if (deepEqual(before ?? null, after ?? null)) return [];
    if (Array.isArray(before ?? []) && Array.isArray(after ?? [])) return listLines(field, (before ?? []) as unknown[], (after ?? []) as unknown[], name);
    if (isObject(before ?? {}) && isObject(after ?? {})) return changeLines(changedFields((before ?? {}) as object, (after ?? {}) as object), name, field);
    // The same field name means something else in the storage settings.
    return [{ label: field === 'interval_s' && within === 'rule' ? t('ux.set.wait') : labelOf(field), text: t('ux.diff.fromTo', { before: valueText(field, before), after: valueText(field, after) }) }];
  });
}
