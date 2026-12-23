import { isObject, type JsonObject } from '@/lib/json';
import { validIdentifier } from '@/lib/identifiers';
import { typeName } from '@/features/ask/shipped';
import { asArray, str } from './model';
import { consumersOfContract, consumersOfSource, sourcesUsingDependency } from './usage';

/**
 * Follow-up list of "Kennung ändern" (#250), computed from the active registry only.
 * Local feedback until the server returns the checked preview.
 */
export type IdentityProblem = 'empty' | 'same' | 'invalid' | 'taken';
export interface IdentityEffects {
  problem?: IdentityProblem;
  /** Display names of what refers to the object today. */
  users: string[];
  /** Home Assistant keeps the entity under the old Kennung (contracts only). */
  keepsProjection: boolean;
}

const nameOf = (config: JsonObject | null | undefined, collection: string, idKey: string, id: string) => {
  const row = asArray(config?.[collection]).filter(isObject).find(item => item[idKey] === id);
  return typeName(str(row?.type_id), str(row?.display_name)) || id;
};

export function identityEffects(config: JsonObject | null | undefined, collection: string, idKey: string, oldId: string, requested: string, current = oldId): IdentityEffects {
  const next = requested.trim();
  const taken = ['sources', 'contracts', collection].some(name => asArray(config?.[name]).filter(isObject)
    .some(row => [row.source_id, row.contract_id, row[idKey]].some(value => typeof value === 'string' && value !== oldId && value.toLowerCase() === next.toLowerCase())));
  const problem: IdentityProblem | undefined = !next ? 'empty' : next === current ? 'same' : !validIdentifier(next) ? 'invalid' : taken ? 'taken' : undefined;
  const users = collection === 'contracts' ? consumersOfContract(config, oldId).map(id => nameOf(config, 'contracts', 'contract_id', id))
    : collection === 'sources' ? (() => { const found = consumersOfSource(config, oldId); return [
      ...found.contracts.map(id => nameOf(config, 'contracts', 'contract_id', id)),
      ...found.bindings.map(id => nameOf(config, 'bindings', 'binding_id', id)),
      ...found.sources.map(id => nameOf(config, 'sources', 'source_id', id))]; })()
    : collection === 'dependencies' ? sourcesUsingDependency(config, oldId).map(id => nameOf(config, 'sources', 'source_id', id))
    : [];
  return { problem, users: [...new Set(users)], keepsProjection: collection === 'contracts' };
}
