import { answerField, askContract } from '@/features/ask/ask';
import { asArray, str } from '@/features/authoring/model';
import { reasonLabel } from '@/i18n/codes';
import { isObject, type JsonObject } from '@/lib/json';
import { useLive } from '@/lib/live-context';
import { useActiveRevision } from '@/lib/queries';
import { useRouteFilters } from '@/lib/route-filters';
import type { Envelope, Registry } from '@/lib/types';

/** The contract the error search looks at, kept in the address so every step shares it. */
export function useSearched(filter?: (envelope: Envelope | undefined) => boolean) {
  const route = useRouteFilters();
  const [requested, setContract] = route.field('contract', '');
  const [hours, setHours] = route.field('hours', '24');
  const active = useActiveRevision();
  const live = useLive();
  const config = active.data?.config;
  const contracts = asArray(config?.contracts).filter(isObject).filter(item => !filter || filter(live.contracts?.[str(item.contract_id)]))
    .map(item => ({ item, id: str(item.contract_id) }));
  // Something that needs help comes first.
  const found = contracts.find(entry => entry.id === requested)
    ?? contracts.find(entry => live.contracts?.[entry.id]?.contract_health === 'degraded') ?? contracts[0];
  return { active, live, config, contracts, found, envelope: found ? live.contracts?.[found.id] : undefined, setContract, hours, setHours };
}

/** Answer and reasons of one stored or current envelope, in the words of the start page. */
export function reading(contract: JsonObject, envelope: Envelope, config: Registry | undefined, now: number) {
  const id = str(contract.contract_id);
  const asked = askContract(contract, { config, live: { [id]: envelope }, now });
  const reasons = [...new Set((answerField(str(contract.type_id), envelope)?.reasons ?? []).map(reason => reasonLabel(reason.code)))];
  return { asked, reasons };
}
