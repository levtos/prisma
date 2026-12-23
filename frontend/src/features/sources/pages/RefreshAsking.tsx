import { Card, Row, Rows, Section } from '@/components/ui/blocks';
import { asArray, asObject, str } from '@/features/authoring/model';
import { contractHref } from '@/features/authoring/ObjectReadLinks';
import { contractTitle } from '@/features/contracts/presentation';
import { t } from '@/i18n';
import { durationText } from '@/lib/duration';
import { isObject, type JsonObject } from '@/lib/json';
import type { Registry } from '@/lib/types';
import type { SourceItem } from './model';

const span = (seconds: number) => seconds < 60 ? t(seconds === 1 ? 'ux.refresh.second' : 'ux.refresh.seconds', { count: seconds }) : durationText(seconds);

/** The name behind a reference of a refresh plan; identifiers are never shown. */
function referenceName(ref: string, items: SourceItem[], contracts: JsonObject[]) {
  const source = items.find(item => item.id === ref);
  if (source) return source.name;
  const contract = contracts
    .filter(row => ref === row.contract_id || ref.startsWith(`${str(row.contract_id)}.`))
    .sort((left, right) => str(right.contract_id).length - str(left.contract_id).length)[0];
  return contract ? contractTitle(contract, str(contract.contract_id)) : t('ux.refresh.signal');
}

function planText(plan: JsonObject, items: SourceItem[], contracts: JsonObject[]) {
  const offsets = asArray(plan.attempt_offsets_s).map(Number);
  const times = offsets.map(offset => offset === 0 ? t('ux.refresh.atOnce') : t('ux.refresh.after', { span: span(offset) })).join(', ');
  const stop = asObject(plan.stop_when);
  const stopRef = stop.ref ? str(stop.ref) + (stop.field ? `.${str(stop.field)}` : '') : '';
  return [
    t('ux.refresh.when', { name: referenceName(str(plan.trigger_ref), items, contracts) }),
    t(offsets.length === 1 ? 'ux.refresh.once' : 'ux.refresh.times', { count: offsets.length, times }),
    t('ux.refresh.end', { span: span(Number(plan.window_s)) }),
    stopRef && t('ux.refresh.stop', { name: referenceName(stopRef, items, contracts) }),
    t('ux.refresh.pause', { span: span(Number(plan.cooldown_s)) }),
  ].filter(Boolean).join(' ');
}

/**
 * Which contracts ask one of these sources again. Read only: attempts and pause
 * belong to the contract's refresh plan, so the setting is changed there.
 */
export function RefreshAsking({ config, sourceIds, items }: { config: Registry; sourceIds: string[]; items: SourceItem[] }) {
  const contracts = asArray(config.contracts).filter(isObject);
  const asking = contracts.filter(row => row.enabled !== false && asArray(asObject(row.refresh_plan).targets).some(target => sourceIds.includes(String(target))));
  return <Section title={t('ux.refresh.title')}>
    {!asking.length ? <Card><p>{t(sourceIds.length === 1 ? 'ux.refresh.noneOne' : 'ux.refresh.noneMany')}</p></Card> : <Rows>
      {asking.map(row => {
        const id = str(row.contract_id);
        return <Row key={id} title={contractTitle(row, id)} sub={planText(asObject(row.refresh_plan), items, contracts)} to={`${contractHref(id)}?edit=1`} />;
      })}
    </Rows>}
  </Section>;
}
