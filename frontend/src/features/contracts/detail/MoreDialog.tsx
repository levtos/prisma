import { useNavigate } from 'react-router';
import { Row, Rows } from '@/components/ui/blocks';
import { Dialog } from '@/components/ui/dialog';
import { asArray } from '@/features/authoring/model';
import { patchObject } from '@/features/authoring/ObjectActions';
import type { SaveRequest } from '@/features/authoring/useSave';
import { ContractExport } from '@/features/registry/ContractExport';
import { t } from '@/i18n';
import { isObject } from '@/lib/json';
import type { Registry } from '@/lib/types';
import { nameList } from './names';
import { flowOf } from './sleep';
import { detailHref, usersOf, type Detail } from './useDetail';

/** Names of the contracts that read this answer directly, and how many of them there are. */
const readers = (detail: Detail) => usersOf(detail.id, detail.config).filter(user => !user.via).map(user => detail.answers.find(row => row.id === user.id)?.name ?? user.id);
const amount = (names: string[]) => names.length === 0 ? 'nobody' : names.length === 1 ? 'one' : 'many';

export function switchRequest(detail: Detail, base: Registry): SaveRequest {
  const off = detail.asked.enabled; const names = readers(detail); const title = t(off ? 'ux.more.off.title' : 'ux.more.on.title', { name: detail.asked.name });
  return { base, config: patchObject(base, 'contracts', 'contract_id', detail.id, { enabled: !off }), title, action: title, message: off ? <span className={names.length ? 'text-warn' : undefined}>{t(`ux.more.off.${amount(names)}`, { names: nameList(names) })}</span> : t('ux.more.on.text') };
}
export function removeRequest(detail: Detail, base: Registry): SaveRequest {
  const names = readers(detail); const contracts = asArray(base.contracts); const last = contracts.length === 1; const title = t('ux.more.remove.title', { name: detail.asked.name });
  return { base, config: { ...base, contracts: contracts.filter(row => !isObject(row) || row.contract_id !== detail.id) }, title: last ? t('ux.more.last.title') : title, action: title,
    message: <span className={last || names.length ? 'text-warn' : undefined}>{last ? t('ux.more.last.text') : t(`ux.more.remove.${amount(names)}`, { names: nameList(names) })}</span> };
}

/** Everything that is done to the contract itself, each with its consequence before it happens. */
export function MoreDialog({ detail, onClose, onSwitch, onRemove }: { detail: Detail; onClose: () => void; onSwitch: () => void; onRemove: () => void }) {
  const navigate = useNavigate(); const go = (to: string) => { onClose(); void navigate(to); };
  return <Dialog open onOpenChange={open => !open && onClose()} title={t('ux.more.title', { name: detail.asked.name })}>
    <Rows>
      <Row title={t('ux.more.rename')} onClick={() => go(flowOf(detail) ? detailHref(detail.id, 'general') : detailHref(detail.id, undefined, '?tab=config'))} />
      {detail.rows && <Row title={t('ux.more.identity')} sub={t('ux.more.identity.sub')} onClick={() => go(detailHref(detail.id, 'identity'))} />}
      <Row title={t(detail.asked.enabled ? 'ux.more.off' : 'ux.more.on')} onClick={onSwitch} />
      <ContractExport contractId={detail.id} source={detail.draftOnly ? 'draft' : 'active'} trigger={open => <Row title={t('ux.more.export')} onClick={open} />} />
      <Row title={t('ux.more.remove')} onClick={onRemove} />
    </Rows>
  </Dialog>;
}
