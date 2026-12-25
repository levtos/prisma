import { readableName } from '@/features/ask/shipped';
import { isObject, deepEqual, type JsonObject } from '@/lib/json';
import { asArray, str } from '@/features/authoring/model';

/** Plain-language differences between two whole states (UX §8.1): who changed, how, not raw paths. */
export const COMPARED = [
  { collection: 'contracts', id: 'contract_id' },
  { collection: 'sources', id: 'source_id' },
  { collection: 'bindings', id: 'binding_id' },
  { collection: 'dependencies', id: 'dependency_id' },
] as const;

export interface Difference {
  collection: (typeof COMPARED)[number]['collection'];
  id: string;
  name: string;
  change: 'added' | 'removed' | 'changed';
  /** Display name and on/off, the two facts a person recognises. */
  name_change?: { before: string; after: string };
  enabled_change?: { before: boolean; after: boolean };
  /** Other top-level entries that differ. */
  more: number;
}

export function differences(before: JsonObject, after: JsonObject): Difference[] {
  const found: Difference[] = [];
  for (const { collection, id: key } of COMPARED) {
    const old = new Map(asArray(before[collection]).filter(isObject).map(row => [str(row[key]), row]));
    const next = new Map(asArray(after[collection]).filter(isObject).map(row => [str(row[key]), row]));
    for (const [id, row] of next) {
      const prior = old.get(id);
      const name = readableName(str(row.display_name)) || id;
      if (!prior) { found.push({ collection, id, name, change: 'added', more: 0 }); continue; }
      const keys = new Set([...Object.keys(prior), ...Object.keys(row)]);
      const changed = [...keys].filter(entry => !deepEqual(prior[entry], row[entry]));
      if (!changed.length) continue;
      const nameChanged = changed.includes('display_name');
      const stateChanged = changed.includes('enabled');
      found.push({
        collection, id, name, change: 'changed',
        name_change: nameChanged ? { before: str(prior.display_name) || id, after: name } : undefined,
        enabled_change: stateChanged ? { before: prior.enabled !== false, after: row.enabled !== false } : undefined,
        more: changed.filter(entry => entry !== 'display_name' && entry !== 'enabled').length,
      });
    }
    for (const [id, row] of old) if (!next.has(id)) found.push({ collection, id, name: readableName(str(row.display_name)) || id, change: 'removed', more: 0 });
  }
  return found;
}

/** True when the target holds no contract although the starting state did. */
export const losesAllContracts = (before: JsonObject, after: JsonObject) => asArray(before.contracts).length > 0 && asArray(after.contracts).length === 0;
