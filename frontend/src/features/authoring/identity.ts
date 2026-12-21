import { isObject, type JsonObject } from '@/lib/json';
import { validIdentifier } from '@/lib/identifiers';
import { asArray, str } from './model';
import { consumersOfContract, consumersOfSource, sourcesUsingDependency } from './usage';

/**
 * Follow-up list of "Kennung ändern" (#250), computed from the active registry only.
 * Nothing is written: the durable identity switch belongs to Prisma 2.0 package 2.
 * The internal identity stays immutable; the old Home Assistant projection stays
 * for existing readers, and the new Kennung is only prepared as a checked alias.
 */
export type IdentityProblem = 'empty' | 'same' | 'invalid' | 'taken';
export interface IdentityEffects {
  problem?: IdentityProblem;
  /** Display names of what refers to the object today. */
  users: string[];
  /** Home Assistant keeps the entity under the old Kennung (contracts only). */
  keepsProjection: boolean;
}

const nameOf = (config: JsonObject | null | undefined, collection: string, idKey: string, id: string) =>
  str(asArray(config?.[collection]).filter(isObject).find(row => row[idKey] === id)?.display_name) || id;

export function identityEffects(config: JsonObject | null | undefined, collection: string, idKey: string, oldId: string, requested: string): IdentityEffects {
  const next = requested.trim();
  const taken = ['sources', 'contracts', collection].some(name => asArray(config?.[name]).filter(isObject)
    .some(row => [row.source_id, row.contract_id, row[idKey]].some(value => typeof value === 'string' && value.toLowerCase() === next.toLowerCase())));
  const problem: IdentityProblem | undefined = !next ? 'empty' : next === oldId ? 'same' : !validIdentifier(next) ? 'invalid' : taken ? 'taken' : undefined;
  const users = collection === 'contracts' ? consumersOfContract(config, oldId).map(id => nameOf(config, 'contracts', 'contract_id', id))
    : collection === 'sources' ? (() => { const found = consumersOfSource(config, oldId); return [
      ...found.contracts.map(id => nameOf(config, 'contracts', 'contract_id', id)),
      ...found.bindings.map(id => nameOf(config, 'bindings', 'binding_id', id)),
      ...found.sources.map(id => nameOf(config, 'sources', 'source_id', id))]; })()
    : collection === 'dependencies' ? sourcesUsingDependency(config, oldId).map(id => nameOf(config, 'sources', 'source_id', id))
    : [];
  return { problem, users: [...new Set(users)], keepsProjection: collection === 'contracts' };
}
