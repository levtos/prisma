import { isObject, type Json, type JsonObject } from './json';
import type { Registry, RevisionRow } from './types';

/** One object an adopted state wrote: what it was before, and what it became. */
export interface AdoptedObject { collection: string; key: string; catalog?: string; before: JsonObject | null; after: JsonObject | null }
export interface AdoptedVersion { revision: number; at: string; operation?: string; draft_id?: string; actor?: JsonObject; entries?: number; objects: AdoptedObject[] }
/** Since Prisma stores single objects, a state is the one after it without its changes. */
export interface Adopted { collections: Record<string, string[]>; catalogs: Record<string, [string, number]>; versions: AdoptedVersion[] }

const rowsOf = (value: Json | undefined) => Array.isArray(value) ? value.filter(isObject) : [];

function undo(config: Registry, version: AdoptedVersion, { collections, catalogs }: Adopted): Registry {
  const next: JsonObject = { ...config };
  for (const change of version.objects) {
    const written = change.after ?? change.before;
    if (change.collection === 'settings') {
      const old = change.before?.values; const now = change.after?.values;
      if (!isObject(old) || !isObject(now)) continue;
      for (const name of Object.keys(now)) if (!(name in old)) delete next[name];
      Object.assign(next, old);
    } else if (change.catalog !== undefined) {
      const [id, number] = catalogs[change.catalog] ?? [];
      next.catalogs = rowsOf(next.catalogs).map(row => {
        if (row.catalog_id !== id || row.version !== number || !isObject(row.entries)) return row;
        const entries = { ...row.entries };
        if (change.before) entries[change.key] = change.before; else delete entries[change.key];
        return { ...row, entries };
      });
    } else if (collections[change.collection]) {
      const fields = collections[change.collection]!;
      const same = (row: JsonObject) => fields.every(field => row[field] === written?.[field]);
      const rows = rowsOf(next[change.collection]); const at = rows.findIndex(same);
      // The entries of a list are rows of their own and are undone as such.
      const before = change.before && change.collection === 'catalogs' && at >= 0 && rows[at]!.entries !== undefined ? { ...change.before, entries: rows[at]!.entries! } : change.before;
      next[change.collection] = before ? at < 0 ? [...rows, before] : rows.with(at, before) : rows.filter(row => !same(row));
    }
  }
  return next as Registry;
}

/** Every stored state, oldest documents and single changes together, newest first. */
export function allStates(stored: RevisionRow[], active: RevisionRow | null, adopted: Adopted): RevisionRow[] {
  const states: RevisionRow[] = [];
  let config = active?.config;
  for (const version of adopted.versions) {
    if (!config || version.revision > (active?.revision ?? 0)) continue;
    states.push({
      revision: version.revision, config, checksum: version.revision === active!.revision ? active!.checksum : '', created_at: version.at,
      ...(version.actor && { actor: version.actor }), ...(version.operation && { operation: version.operation }), ...(version.draft_id && { draft_id: version.draft_id }), ...(version.entries && { entries: version.entries }),
    });
    config = undo(config, version, adopted);
  }
  const known = new Set(states.map(row => row.revision));
  return [...states, ...stored.filter(row => !known.has(row.revision))].sort((a, b) => b.revision - a.revision);
}
