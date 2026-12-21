import { t } from '@/i18n';
import { Collapsible } from '@/components/ui/controls';
import { deepEqual, isObject } from '@/lib/json';
import { fieldLabel } from '@/i18n/codes';

export interface FieldChange {
  field: string;
  before: unknown;
  after: unknown;
}

export function changedFields(before: object, after: object): FieldChange[] {
  const left = before as Record<string, unknown>;
  const right = after as Record<string, unknown>;
  return [...new Set([...Object.keys(left), ...Object.keys(right)])]
    .filter(field => !deepEqual(left[field], right[field]))
    .map(field => ({ field, before: left[field], after: right[field] }));
}

function valueLabel(value: unknown): string {
  if (value == null || value === '') return '—';
  if (typeof value === 'string') return value;
  if (typeof value === 'boolean') return t(value ? 'editors.common.wahr_167f97' : 'editors.common.falsch_b3c3e0');
  return JSON.stringify(value);
}

/** Short plain sentence for one list entry: "name → target" when it links, else its readable scalars. */
function itemLabel(item: unknown): string {
  if (!isObject(item)) return valueLabel(item);
  const first = ['display_name', 'name', 'label', 'title'].map(key => item[key]).find(value => typeof value === 'string' && value);
  const target = ['ref', 'target', 'source_id', 'contract_id'].map(key => item[key]).find(value => typeof value === 'string' && value);
  if (first && target) return t('diff.list.link', { name: first, target });
  if (first || target) return String(first ?? target);
  return Object.values(item).filter(value => typeof value === 'string' || typeof value === 'number').slice(0, 3).join(' · ') || valueLabel(item);
}
const itemKey = (item: unknown) => isObject(item) && typeof item.name === 'string' ? item.name : null;

/** What a list change means in words: added, removed and changed entries. */
export function listChanges(before: unknown[], after: unknown[]) {
  const named = [...before, ...after].every(item => itemKey(item) !== null);
  const added: string[] = []; const removed: string[] = []; const changed: string[] = [];
  if (named) {
    for (const item of after) { const old = before.find(entry => itemKey(entry) === itemKey(item)); if (!old) added.push(itemLabel(item)); else if (!deepEqual(old, item)) changed.push(itemLabel(item)); }
    for (const item of before) if (!after.some(entry => itemKey(entry) === itemKey(item))) removed.push(itemLabel(item));
  } else {
    for (const item of after) if (!before.some(entry => deepEqual(entry, item))) added.push(itemLabel(item));
    for (const item of before) if (!after.some(entry => deepEqual(entry, item))) removed.push(itemLabel(item));
  }
  return { added, removed, changed };
}

function Change({ change }: { change: FieldChange }) {
  const before = change.before ?? []; const after = change.after ?? [];
  if (!Array.isArray(before) || !Array.isArray(after)) return <dd className="whitespace-pre-wrap [overflow-wrap:anywhere]">{valueLabel(change.before)} → {valueLabel(change.after)}</dd>;
  const found = listChanges(before, after);
  return <dd className="space-y-1">
    {found.added.length > 0 && <p>{t('diff.list.added', { items: found.added.join('; ') })}</p>}
    {found.changed.length > 0 && <p>{t('diff.list.changed', { items: found.changed.join('; ') })}</p>}
    {found.removed.length > 0 && <p>{t('diff.list.removed', { items: found.removed.join('; ') })}</p>}
    <Collapsible title={t('diff.technical')}><pre className="max-h-40 overflow-auto whitespace-pre-wrap text-xs text-muted [overflow-wrap:anywhere]">{valueLabel(change.before)} → {valueLabel(change.after)}</pre></Collapsible>
  </dd>;
}

export function FieldChanges({ changes }: { changes: FieldChange[] }) {
  if (!changes.length) return null;
  return <dl className="space-y-2">{changes.map(change => <div key={change.field}>
    <dt className="font-medium">{fieldLabel(change.field)}</dt>
    <Change change={change} />
  </div>)}</dl>;
}
