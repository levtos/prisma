import { asArray, asObject, str } from '@/features/authoring/model';
import { contractSources, type ContractSource } from '@/features/contracts/presentation';
import { isObject } from '@/lib/json';
import type { HaEntity } from '@/lib/types';
import { openMembers, type AskContext } from './ask';

/**
 * The source that decided an answer: of a zone the first open member, otherwise the
 * only source of the contract. Null when more than one source could have decided.
 */
export function reporterOf(id: string, context: Pick<AskContext, 'config' | 'live'>, entities: HaEntity[] = [], depth = 0): ContractSource | null {
  if (depth > 8) return null;
  const config = context.config ?? null;
  const contract = asArray(config?.contracts).filter(isObject).find(item => item.contract_id === id);
  if (!contract) return null;
  if (contract.type_id === 'opening_zone.facts') {
    const open = openMembers(contract, context).find(member => member.value === 'open') ?? openMembers(contract, context).find(member => member.value === 'tilted');
    return open ? reporterOf(open.id, context, entities, depth + 1) : null;
  }
  const inputs = contractSources(id, config, entities); const targets = [...new Map(inputs.map(input => [`${input.kind}:${input.id}`, input])).values()];
  if (targets.length !== 1) return null;
  return targets[0]!.kind === 'source' ? targets[0]! : reporterOf(targets[0]!.id, context, entities, depth + 1);
}
export const definitionOf = (config: AskContext['config'], contract: { type_id?: unknown; type_version?: unknown } | undefined) =>
  asObject(asArray(config?.definitions).filter(isObject).find(row => row.type_id === contract?.type_id && row.type_version === contract?.type_version));
export const ruleText = (config: AskContext['config'], contract: { type_id?: unknown; type_version?: unknown } | undefined) => str(definitionOf(config, contract).description);
