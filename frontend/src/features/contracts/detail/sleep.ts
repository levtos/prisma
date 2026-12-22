import { asArray, asObject, str } from '@/features/authoring/model';
import { resolveRef } from '@/features/authoring/usage';
import { isObject, type JsonObject } from '@/lib/json';
import type { Registry } from '@/lib/types';
import type { Detail } from './useDetail';

/** The internal contract that carries the wake plan and all signals for this answer. */
export function flowContract(id: string, config: Registry | null | undefined): JsonObject | null {
  const contracts = asArray(config?.contracts).filter(isObject); const own = contracts.find(row => row.contract_id === id);
  if (!own || !/^(sleep\.(flow|state_view)|wake\.plan_view)$/.test(str(own.type_id))) return null;
  if (own.type_id === 'sleep.flow') return own;
  for (const input of asArray(own.inputs).filter(isObject)) { const target = resolveRef(str(input.ref), config); const found = target?.kind === 'contract' && contracts.find(row => row.contract_id === target.id && row.type_id === 'sleep.flow'); if (found) return found; }
  return null;
}
export const flowOf = (detail: Detail): string | null => str(flowContract(detail.id, detail.config)?.contract_id) || null;
/** The answer "Wann wirst du geweckt?" that belongs to the same sleep flow. */
export const wakePlanOf = (detail: Detail) => { const flow = flowOf(detail); return detail.answers.find(item => item.typeId === 'wake.plan_view' && str(flowContract(item.id, detail.config)?.contract_id) === flow) ?? null; };
export const wakeSettings = (flow: JsonObject | null) => { const value = asObject(flow?.parameters).wake_settings; return isObject(value) ? value : null; };
