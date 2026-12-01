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
}

export interface ObjectPreview {
  preview_id?: string;
  object_id: string;
  operation: 'create' | 'update' | 'delete';
  row_version: number | null;
  changed_fields: string[];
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

/** Reads the open row version and asks the server for the save's effects. */
export async function previewObject(item: PlannedObject): Promise<ObjectPreview> {
  let rowVersion: number | null = null;
  try {
    rowVersion = (await api<{ row_version: number }>(path(item))).row_version;
  } catch (failure) {
    if (!(failure instanceof ApiError) || failure.status !== 404) throw failure;
  }
  const body = item.payload === null ? { row_version: rowVersion, delete: true } : { row_version: rowVersion, payload: item.payload };
  return api<ObjectPreview>(`${path(item)}/preview`, { method: 'POST', body, interactive: true });
}

export function saveObject(item: PlannedObject, preview: ObjectPreview): Promise<ObjectSaved> {
  return api<ObjectSaved>(`${path(item)}/save`, {
    method: 'POST',
    body: { preview_id: preview.preview_id, request_id: crypto.randomUUID() },
    interactive: true,
  });
}
