import { t } from '@/i18n';
import { deepEqual } from '@/lib/json';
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

export function FieldChanges({ changes }: { changes: FieldChange[] }) {
  if (!changes.length) return null;
  return <dl className="space-y-2">{changes.map(change => <div key={change.field}>
    <dt className="font-medium">{fieldLabel(change.field)}</dt>
    <dd className="whitespace-pre-wrap [overflow-wrap:anywhere]">{valueLabel(change.before)} → {valueLabel(change.after)}</dd>
  </div>)}</dl>;
}
