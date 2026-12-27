import { useEffect, useState } from 'react';
import { Navigate, useLocation, useNavigate, useParams, useSearchParams } from 'react-router';
import { PageLoading } from '@/components/PageLoading';
import { StateCard } from '@/components/StateCard';
import { usePluginIds } from './pluginIds';
import { PluginId } from './PluginId';
import { BackLink, ButtonLink, PageHead, Segments } from '@/components/ui/blocks';
import { Dialog } from '@/components/ui/dialog';
import { useSave } from '@/features/authoring/useSave';
import { WakePart, WAKE_PARTS } from '@/features/wake/WakePart';
import { WakePlanView } from '@/features/wake/WakePlanView';
import { t } from '@/i18n';
import type { Registry } from '@/lib/types';
import { ContractEditDialog } from './ContractEditDialog';
import { BedtimePage } from './detail/BedtimePage';
import { WhyRows } from './detail/blocks';
import { DetailsPage } from './detail/DetailsPage';
import { DaysPage } from './detail/DaysPage';
import { ChangeList, HistoryView } from './detail/HistoryView';
import { IdentityPage } from './detail/IdentityPage';
import { LimitsPage } from './detail/LimitsPage';
import { MoreDialog, removeRequest, switchRequest } from './detail/MoreDialog';
import { SettingsView } from './detail/SettingsView';
import { flowContract } from './detail/sleep';
import { StateView } from './detail/StateView';
import { UsersPage } from './detail/UsersPage';
import { detailHref, useDetail, type Detail } from './detail/useDetail';
import { whyTitle } from './detail/why';

/** `?tab=` of earlier versions stays valid, also inside saved links. */
const TABS: Record<string, 'state' | 'history' | 'config'> = { state: 'state', history: 'history', config: 'config', settings: 'config' };

/** A contract as question and answer: its state, what it was before and how it is set up. */
export default function ContractDetailPage() {
  const { contractId = '' } = useParams();
  return <ContractDetail key={contractId} id={contractId} />;
}

function ContractDetail({ id }: { id: string }) {
  const identifier = usePluginIds()(id);
  const { part } = useParams(); const [params, setParams] = useSearchParams(); const navigate = useNavigate(); const { state } = useLocation(); const { detail, pending } = useDetail(id);
  const [more, setMore] = useState(false); const [editing, setEditing] = useState<Registry | null>(null); const [removed, setRemoved] = useState(false);
  const { review, dialog } = useSave(request => { if (request.config.contracts !== undefined && !(request.config.contracts as { contract_id?: string }[]).some(row => row.contract_id === id)) { setRemoved(true); void navigate('/contracts/list/all', { replace: true }); } });
  const without = (name: string) => setParams(previous => { const next = new URLSearchParams(previous); next.delete(name); return next; }, { replace: true, state });
  const wanted = params.get('edit') === '1';
  useEffect(() => { if (wanted && detail && !editing) setEditing(detail.config); }, [wanted, !!detail]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!detail) return pending || removed ? <PageLoading title={t('alpha7.nav.contracts')} /> : <>
    <BackLink to="/contracts/list/all">{t('ux.contract.all')}</BackLink>
    <PageHead title={t('alpha7.nav.contracts')} />
    <StateCard title={t('ux.contract.missing')} text={t('ux.contract.missing.text')}><ButtonLink primary to="/contracts/list/all">{t('ux.contracts.showAll')}</ButtonLink></StateCard>
  </>;
  const exact = () => setEditing(detail.config);
  const editor = editing && <ContractEditDialog contractId={id} base={editing} onClose={() => { setEditing(null); if (wanted) without('edit'); }} />;
  if (params.get('tab') === 'deps') return <Navigate replace to={detailHref(id, 'details')} />;
  const dialogs = <>{more && <MoreDialog detail={detail} onClose={() => setMore(false)} onSwitch={() => { setMore(false); review(switchRequest(detail, detail.config)); }} onRemove={() => { setMore(false); review(removeRequest(detail, detail.config)); }} />}{dialog}{editor}</>;
  if (part) return <><PartBack part={part} detail={detail} from={params.get('from')} /><Part part={part} detail={detail} onExact={exact} onMore={() => setMore(true)} />{dialogs}</>;

  const tab = TABS[params.get('tab') ?? (params.get('view') === 'history' ? 'history' : 'state')] ?? 'state'; const wake = flowContract(id, detail.config);
  const settings = { onMore: () => setMore(true), onExact: exact };
  return <>
    <BackLink to="/contracts/list/all">{t('ux.contract.all')}</BackLink>
    <PageHead title={detail.draftOnly ? t('ux.contract.draft.title') : detail.asked.title} sub={detail.asked.question || detail.draftOnly ? t('ux.contract.named', { name: detail.asked.name }) : detail.asked.room || undefined} />
    {!detail.draftOnly && identifier && <PluginId key={identifier} id={identifier} />}
    <Segments label={t('ux.contract.tabs')} items={([['state', 'state'], ['history', 'history'], ['config', 'settings']] as const).map(([key, label]) => ({ to: detailHref(id, undefined, key === 'state' ? '' : `?tab=${key}`), label: t(`ux.contract.${label}`), current: tab === key }))} />
    {tab === 'state' ? <StateView detail={detail} onMore={settings.onMore} /> : tab === 'history' ? <HistoryView detail={detail} /> : wake ? <WakePlanView detail={detail} onMore={settings.onMore} /> : <SettingsView detail={detail} {...settings} />}
    {params.get('why') === '1' && <Dialog open onOpenChange={open => !open && without('why')} title={whyTitle(detail)} footer={<ButtonLink className="w-full justify-center" to={detailHref(id)}>{t('ux.contract.backTo')}</ButtonLink>}><WhyRows detail={detail} /></Dialog>}
    {dialogs}
  </>;
}

/** Where a page of the contract was opened from. */
function PartBack({ part, detail, from }: { part: string; detail: Detail; from: string | null }) {
  const { id, asked } = detail;
  if (part === 'changes' || part === 'days') return <BackLink to={detailHref(id, undefined, '?tab=history')}>{t('ux.history.backTo', { name: asked.name })}</BackLink>;
  if (part === 'order') return <BackLink to={detailHref(id, 'rules')}>{t('ux.wake.edit')}</BackLink>;
  if (part in WAKE_PARTS) return <BackLink to={detailHref(id, undefined, '?tab=config')}>{t('ux.wake.title')}</BackLink>;
  const origin = part === 'limits' && from ? detail.answers.find(item => item.id === from) : undefined;
  return <BackLink to={detailHref(origin?.id ?? id)}>{origin?.title ?? asked.title}</BackLink>;
}

function Part({ part, detail, onExact, onMore }: { part: string; detail: Detail; onExact: () => void; onMore: () => void }) {
  if (part === 'changes') return <><PageHead title={t('ux.history.changes')} sub={t('ux.contract.named', { name: detail.asked.name })} /><ChangeList detail={detail} /></>;
  if (part === 'days') return <DaysPage detail={detail} />;
  if (part === 'users') return <UsersPage detail={detail} />;
  if (part === 'identity') return <IdentityPage detail={detail} />;
  if (part === 'limits') return <LimitsPage detail={detail} />;
  if (part === 'bedtime') return <BedtimePage detail={detail} />;
  if (part in WAKE_PARTS) return <WakePart part={part as keyof typeof WAKE_PARTS} detail={detail} onMore={onMore} onExact={onExact} />;
  return <DetailsPage detail={detail} onExact={onExact} />;
}
