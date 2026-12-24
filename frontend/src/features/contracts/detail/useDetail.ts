import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { askContract, type Asked } from '@/features/ask/ask';
import { useAsked } from '@/features/ask/useAsked';
import { reporterOf } from '@/features/ask/why';
import { typeKey, type TypeEntry } from '@/features/authoring/catalog';
import { asArray, asObject, str, type FieldSchema } from '@/features/authoring/model';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { consumersOfContract, resolveRef } from '@/features/authoring/usage';
import { effectiveRule } from '@/features/sources/freshness';
import { refusedAssumptions } from '@/features/sources/pages/assumed';
import { useCurrentSources } from '@/features/sources/pages/model';
import { useHaCatalog } from '@/features/sources/useHaCatalog';
import { api } from '@/lib/api';
import { isObject, type JsonObject } from '@/lib/json';
import { useObjectStorage } from '@/lib/queries';
import type { ContractDiagnosis, Envelope, FieldValue, Registry } from '@/lib/types';
import { contractSources, fieldsForContract, type ContractSource } from '../presentation';

export const detailHref = (id: string, part?: string, query = '') => `/contracts/view/${encodeURIComponent(id)}${part ? `/${part}` : ''}${query}`;

/** Everything a block of the contract detail needs, read once. */
export interface Detail {
  id: string;
  contract: JsonObject;
  asked: Asked;
  config: Registry;
  rows: boolean;
  /** Exists only in an open draft and has no answer yet. */
  draftOnly: boolean;
  envelope: Envelope | null;
  live: Record<string, Envelope> | null;
  stale: boolean;
  now: number;
  entry?: TypeEntry;
  types: TypeEntry[];
  fields: Record<string, FieldSchema>;
  sources: ContractSource[];
  /** The values this answer was worked out from; empty while they do not belong to the shown answer. */
  inputs: Record<string, FieldValue>;
  /** The one source that decided the answer, when there is exactly one. */
  reporter: ContractSource | null;
  /** Until when the last report of that source counts. */
  validUntil: number | null;
  answers: Asked[];
  /** Sources that stay unknown only because their device assumes the value. */
  refused: ReadonlySet<string>;
}

export function useDetail(id: string): { detail: Detail | null; pending: boolean } {
  const { asked, internal, contracts, types: activeTypes, config: active, live, now, pending } = useAsked();
  const source = useAuthoringSource(); const rows = useObjectStorage();
  const config = source.config ?? active;
  const ha = useHaCatalog(asArray(config?.bindings).filter(isObject).some(binding => str(asObject(binding.adapter).kind).startsWith('ha_')));
  const contract = asArray(config?.contracts).filter(isObject).find(row => row.contract_id === id);
  const existing = contracts.some(row => row.contract_id === id);
  const draftOnly = !!contract && !existing && source.source === 'draft';
  const envelope = live.contracts?.[id] ?? null;
  const sources = useMemo(() => contractSources(id, config, ha.entities), [id, config, ha.entities]);
  const facts = useQuery({ queryKey: ['contract-inputs', id, envelope?.registry_revision, envelope?.epoch_id, envelope?.publication_seq], queryFn: () => api<ContractDiagnosis>(`diagnostics/contracts/${encodeURIComponent(id)}?include_inputs=1`), enabled: !!envelope && sources.length > 0 && !live.stale, retry: false });
  const current = useCurrentSources(); const refused = useMemo(() => refusedAssumptions(current.data), [current.data]);
  if (!config || !contract) return { detail: null, pending: pending || source.loading };
  const types = config === active ? activeTypes : source.types;
  const answers = [...asked, ...internal];
  const reporter = reporterOf(id, { config, live: live.contracts }, ha.entities);
  const inputs = facts.data?.registry_revision === envelope?.registry_revision && facts.data?.input_epoch_id === envelope?.epoch_id ? facts.data?.inputs ?? {} : {};
  return { pending: false, detail: {
    id, contract, config, rows, draftOnly, envelope, live: live.contracts ?? null, stale: live.stale, now, types, sources, inputs, reporter, answers, refused,
    asked: answers.find(item => item.id === id) ?? askContract(contract, { config, live: null, now }),
    entry: types.find(item => item.key === typeKey(str(contract.type_id), Number(contract.type_version))),
    fields: existing ? fieldsForContract(contract, config, types) : {},
    validUntil: reporter ? expiryOf(reporter, config, live.contracts) : null,
  } };
}

/** Last report plus the stored time a report may be missing; null when the rule has no such time. */
function expiryOf(reporter: ContractSource, config: Registry, live: Record<string, Envelope> | null | undefined): number | null {
  const source = asArray(config.sources).filter(isObject).find(row => row.source_id === reporter.id);
  const rule = effectiveRule(config, source ?? {}); const seconds = Number(rule.interval_s);
  if (!['periodic_ttl', 'report_heartbeat'].includes(str(rule.mode)) || !(seconds > 0)) return null;
  const owner = consumersOf(config, reporter.id).map(id => live?.[id]?.fields.value?.measured_at).filter((at): at is string => !!at).sort().at(-1);
  const at = Date.parse(owner ?? '');
  return Number.isFinite(at) ? at + seconds * 1000 : null;
}
const consumersOf = (config: Registry, sourceId: string) => asArray(config.contracts).filter(isObject).filter(row => asArray(row.inputs).filter(isObject).some(input => resolveRef(str(input.ref), config)?.id === sourceId)).map(row => str(row.contract_id));

export interface User { id: string; via: string | null }
/** Who reads this answer: directly, or through another contract. Internal steps count as the way, not as a user. */
export function usersOf(id: string, config: Registry | null): User[] {
  const found = new Map<string, User>(); const internal = new Set(asArray(config?.contracts).filter(isObject).filter(row => row.type_id === 'sleep.flow').map(row => str(row.contract_id)));
  const visit = (target: string, via: string | null, depth: number) => {
    if (depth > 32) return;
    for (const user of consumersOfContract(config, target)) {
      if (user === id || found.has(user)) continue;
      if (!internal.has(user)) found.set(user, { id: user, via });
      visit(user, internal.has(user) ? via : via ?? user, depth + 1);
    }
  };
  // Breadth first for the direct users, so that nobody is listed as indirect by accident.
  for (const user of consumersOfContract(config, id)) if (!internal.has(user)) found.set(user, { id: user, via: null });
  for (const user of consumersOfContract(config, id)) visit(user, internal.has(user) ? null : user, 1);
  return [...found.values()];
}
