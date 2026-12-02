import type { EditorialEntry } from '@/features/editorial/model';
import { api, ApiError } from '@/lib/api';
import { deepEqual } from '@/lib/json';
import type { Registry } from '@/lib/types';

/** Objects that row storage saves one by one, each with its own preview (ADR 0035). */
export const OBJECT_COLLECTIONS = [
  { collection: 'dependencies', kind: 'dependency', id: 'dependency_id' },
  { collection: 'sources', kind: 'source', id: 'source_id' },
  { collection: 'bindings', kind: 'binding', id: 'binding_id' },
  { collection: 'contracts', kind: 'contract', id: 'contract_id' },
] as const;

export type ObjectKindName = (typeof OBJECT_COLLECTIONS)[number]['kind'];

export interface PlannedObject {
  kind: ObjectKindName;
  id: string;
  /** The saved object, or null when the change removes it. */
  payload: Record<string, unknown> | null;
  rowVersion?: number | null;
  basis?: Record<string, unknown> | null;
  editorial?: EditorialEntry;
}

export interface ObjectPreview {
  preview_id?: string;
  object_id: string;
  operation: 'create' | 'update' | 'delete';
  row_version: number | null;
  changed_fields: string[];
  field_changes?: { field: string; before: unknown; after: unknown }[];
  affected_contracts: string[];
  affected_count: number;
  findings: unknown[];
}

export interface ObjectSaved {
  object_id: string;
  row_version: number;
  affected_contracts: number;
}

type Row = Record<string, unknown>;

const rows = (doc: Registry, collection: string): Row[] => {
  const value = (doc as Record<string, unknown>)[collection];
  return Array.isArray(value) ? (value as Row[]) : [];
};

/**
 * The single object an editor changed, or null when the change is not exactly one
 * object of these kinds (several objects, templates, catalogs, settings). Those keep
 * the multi-change path with its own preview.
 */
export function plannedObject(active: Registry, next: Registry): PlannedObject | null {
  const kept = (doc: Registry) =>
    Object.fromEntries(Object.entries(doc).filter(([key]) => !OBJECT_COLLECTIONS.some(item => item.collection === key)));
  if (!deepEqual(kept(active), kept(next))) return null;
  const changes: PlannedObject[] = [];
  for (const { collection, kind, id } of OBJECT_COLLECTIONS) {
    const before = new Map(rows(active, collection).map(row => [String(row[id]), row]));
    const after = new Map(rows(next, collection).map(row => [String(row[id]), row]));
    for (const [key, row] of after) if (!deepEqual(before.get(key), row)) changes.push({ kind, id: key, payload: row });
    for (const key of before.keys()) if (!after.has(key)) changes.push({ kind, id: key, payload: null });
  }
  return changes.length === 1 ? changes[0]! : null;
}

const path = (item: Pick<PlannedObject, 'kind' | 'id'>) => `registry/objects/${item.kind}/${encodeURIComponent(item.id)}`;

export interface ObjectRow<T = Record<string, unknown>> {
  row_version: number;
  payload: T;
}

export function readObjectRow<T = Record<string, unknown>>(kind: string, id: string, version?: number): Promise<ObjectRow<T>> {
  const resource = `registry/objects/${kind}/${encodeURIComponent(id)}`;
  return api<ObjectRow<T>>(version === undefined ? resource : `${resource}?version=${version}`);
}

export function objectBasis(config: Registry, item: PlannedObject): Record<string, unknown> | null {
  const field = OBJECT_COLLECTIONS.find(collection => collection.kind === item.kind)!;
  return rows(config, field.collection).find(row => row[field.id] === item.id) ?? null;
}

export async function previewObject(item: PlannedObject): Promise<ObjectPreview> {
  let rowVersion = item.rowVersion;
  if (rowVersion === undefined) {
    let opened: ObjectRow | null = null;
    try {
      opened = await readObjectRow(item.kind, item.id);
    } catch (failure) {
      if (!(failure instanceof ApiError) || failure.status !== 404) throw failure;
    }
    if (item.basis !== undefined && !deepEqual(item.basis, opened?.payload ?? null)) {
      throw new ApiError(409, 'object_version_conflict', [], item.id);
    }
    rowVersion = opened?.row_version ?? null;
  }
  const body = item.payload === null ? { row_version: rowVersion, delete: true } : { row_version: rowVersion, payload: item.payload, editorial: item.editorial };
  return api<ObjectPreview>(`${path(item)}/preview`, { method: 'POST', body, interactive: true });
}

export function saveObject(item: PlannedObject, preview: ObjectPreview, requestId: string): Promise<ObjectSaved> {
  return api<ObjectSaved>(`${path(item)}/save`, {
    method: 'POST',
    body: { preview_id: preview.preview_id, request_id: requestId },
    interactive: true,
  });
}
