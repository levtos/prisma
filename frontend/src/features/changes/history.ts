import { asArray, str } from '@/features/authoring/model';
import { deepEqual, isObject, type JsonObject } from '@/lib/json';
import type { Registry, RevisionRow } from '@/lib/types';

/** One state of one contract: the whole entry, and the stored state that introduced it. */
export interface Edition { number: number; row: JsonObject; since: RevisionRow }

export const contractsOf = (config: Registry | undefined) => asArray(config?.contracts).filter(isObject);

/**
 * A contract has no versions of its own. Its history is read from the stored
 * states: every state in which the entry differs from the one before is a new one.
 */
export function editions(revisions: RevisionRow[], contractId: string): Edition[] {
  const found: Edition[] = [];
  for (const revision of [...revisions].sort((a, b) => a.revision - b.revision)) {
    const row = contractsOf(revision.config).find(item => str(item.contract_id) === contractId);
    if (row && !deepEqual(found.at(-1)?.row, row)) found.push({ number: found.length + 1, row, since: revision });
  }
  return found;
}

/** Today's state with this one contract as it was; everything else stays. */
export const withContract = (config: Registry, row: JsonObject): Registry =>
  ({ ...config, contracts: contractsOf(config).map(item => item.contract_id === row.contract_id ? row : item) });
