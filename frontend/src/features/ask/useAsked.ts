import { useMemo } from 'react';
import { asArray, str } from '@/features/authoring/model';
import { typeCatalog } from '@/features/authoring/catalog';
import { currentContractEnvelope, fieldsForContract } from '@/features/contracts/presentation';
import { useEditorial } from '@/features/editorial/Editorial';
import { isObject } from '@/lib/json';
import { useLive } from '@/lib/live-context';
import { useNow } from '@/lib/now';
import { useActiveRevision, useCapabilities, useObjectStorage } from '@/lib/queries';
import { useCurrentSources } from '@/features/sources/pages/model';
import { restingSources } from '@/features/sources/pages/resting';
import { askContract, isInternal } from './ask';

/** Every contract of the active state as question and answer. Works with the last known values while the connection is gone. */
export function useAsked() {
  const snapshot = useLive(); const rows = useObjectStorage(); const active = useActiveRevision(); const caps = useCapabilities(); const editorial = useEditorial(); const now = useNow();
  const config = active.data?.config ?? null;
  const types = useMemo(() => typeCatalog(caps.data, config), [caps.data, config]);
  const contracts = useMemo(() => asArray(config?.contracts).filter(isObject), [config]);
  const revision = active.data?.revision;
  // An answer counts only for the saved state it was worked out for.
  const live = useMemo(() => ({ ...snapshot, contracts: snapshot.contracts && Object.fromEntries(Object.entries(snapshot.contracts).filter(([, envelope]) => currentContractEnvelope(envelope, revision, snapshot.registryRevision, rows))) }), [snapshot, revision, rows]);
  const metadata = editorial.data;
  const current = useCurrentSources().data; const reports = useMemo(() => new Map(current?.map(row => [row.source_id, row.value])), [current]);
  const resting = useMemo(() => restingSources(config, current), [config, current]);
  const all = useMemo(() => contracts.map(contract => {
    const row = [...metadata?.draft_items ?? [], ...metadata?.items ?? []].find(item => item.object.kind === 'contract' && item.object.id === str(contract.contract_id));
    return askContract(contract, { config, live: live.contracts, now, reports, resting, fields: fieldsForContract(contract, config, types), category: row?.category, room: row && row.room.mode !== 'none' ? row.room.name : '' });
  }), [contracts, metadata, config, live.contracts, now, reports, resting, types]);
  const asked = useMemo(() => all.filter((_, index) => !isInternal(contracts[index]!)), [all, contracts]);
  /** Helper contracts without a question of their own; lists leave them out, search and links reach them. */
  const internal = useMemo(() => all.filter((_, index) => isInternal(contracts[index]!)), [all, contracts]);
  return { asked, internal, contracts, types, config, live, now, reports, resting, pending: active.isPending, error: active.error, empty: active.isSuccess && contracts.length === 0 };
}
