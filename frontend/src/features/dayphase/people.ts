import { asArray, str } from '@/features/authoring/model';
import { t } from '@/i18n';
import { isObject } from '@/lib/json';
import type { Envelope, Registry } from '@/lib/types';

/** People on the day bar (UX §7.2a). The state always comes from a contract, never from a guess. */
export type PersonState = 'home' | 'away' | 'asleep' | 'unknown';
export interface DayPerson { id: string; name: string; state: PersonState; figure: number; colour: number; contractId: string; image?: string }

const usable = (envelope: Envelope | undefined) => {
  const field = envelope?.enabled === false ? undefined : envelope?.fields?.value;
  return field && ['valid', 'held'].includes(field.status) ? field.value : undefined;
};
const personOf = (contractId: string) => /^[a-z0-9_-]+\.([a-z0-9_-]+)\./i.exec(contractId)?.[1];
const titled = (id: string) => id.split(/[_-]+/).map(part => part.charAt(0).toLocaleUpperCase('de') + part.slice(1)).join(' ');

/** One figure per `presence.<person>.…` contract; more people need no change of the card. */
export function peopleOf(config: Registry | null | undefined, live: Record<string, Envelope> | null | undefined, stale = false): DayPerson[] {
  const contracts = asArray(config?.contracts).filter(isObject).filter(contract => contract.enabled !== false);
  const places = contracts.filter(contract => contract.type_id === 'presence.location');
  const sleepers = contracts.filter(contract => contract.type_id === 'sleep.state_view');
  const single = places.length === 1;
  return places.flatMap((contract, index) => {
    const contractId = str(contract.contract_id);
    const id = personOf(contractId);
    if (!id && !single) return [];
    const place = stale ? undefined : usable(live?.[contractId]);
    const sleeper = single && sleepers.length === 1 ? sleepers[0] : sleepers.find(item => id && personOf(str(item.contract_id)) === id);
    const asleep = !stale && sleeper !== undefined && usable(live?.[str(sleeper.contract_id)]) === 'sleep';
    const state: PersonState = typeof place !== 'string' ? 'unknown' : place !== 'home' ? 'away' : asleep ? 'asleep' : 'home';
    return [{ id: id ?? contractId, name: id ? titled(id) : '', state, figure: index % 4, colour: index % 3, contractId }];
  });
}

export const personText = (person: DayPerson) => person.name ? t(`ux.person.${person.state}`, { name: person.name }) : t(`ux.person.you.${person.state}`);
