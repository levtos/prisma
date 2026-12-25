import { AlarmClock, Moon, Music } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { StateCard } from '@/components/StateCard';
import { Actions, ButtonLink, Card, Grid, Hero, Row, Rows, Stack, TextLink } from '@/components/ui/blocks';
import { problemSources } from '@/features/overview/overviewModel';
import { mediaDetail } from '@/features/ask/media';
import { catalogHref, newTitle, waitsForTitle } from '@/features/attention/attention';
import { useNeeds } from '@/features/attention/useNeeds';
import { asArray, str } from '@/features/authoring/model';
import { isObject } from '@/lib/json';
import { sentence } from '@/features/ask/words';
import { hasTranslation, t } from '@/i18n';
import { api } from '@/lib/api';
import { historyPath } from '@/lib/queries';
import type { HistoryPage } from '@/lib/types';
import { sinceText, whenText } from '@/lib/when';
import { AnswerBlock, manyReports, MembersBlock, MoreBlock, sinceClock, TodayBlock, UsersBlock, WhenceBlock, WhyBlock } from './blocks';
import { flowOf, wakePlanOf } from './sleep';
import { detailHref, type Detail } from './useDetail';

export function StateView({ detail, onMore }: { detail: Detail; onMore: () => void }) {
  if (detail.draftOnly) return <Card><Hero as="h2" sub={t('ux.contract.draft.text')}>{t('ux.contract.draft.hero')}</Hero><Actions><ButtonLink primary to="/changes/drafts">{t('ux.contract.draft.action')}</ButtonLink></Actions></Card>;
  if (!detail.asked.enabled) return <SwitchedOff detail={detail} />;
  const silent = silentSource(detail);
  if (silent) return <Stack>{silent.manual
    ? <StateCard title={t('ux.contract.noReport.manual')} text={t('ux.contract.noReport.manualText')}><ButtonLink primary to={silent.to}>{t('ux.contract.noReport.manualAction')}</ButtonLink></StateCard>
    : <StateCard title={t('ux.contract.noReport.title')} text={t('ux.contract.noReport.text')} note={t('ux.contract.noReport.note')}><ButtonLink primary to={silent.to}>{t('ux.contract.noReport.action')}</ButtonLink></StateCard>}<MoreBlock detail={detail} onMore={onMore} /></Stack>;
  if (!detail.envelope) return <Stack><StateCard kind="wait" title={t('ux.ask.unknown')} text={t('ux.contract.waiting')} live /><MoreBlock detail={detail} onMore={onMore} /></Stack>;
  const sleep = detail.asked.typeId === 'sleep.state_view'; const many = manyReports(detail);
  return <Grid>
    <Stack>
      {sleep ? <SleepBlock detail={detail} /> : <AnswerBlock detail={detail} />}
      {!sleep && many && <WhyBlock detail={detail} />}
      <TodayBlock detail={detail} />
    </Stack>
    <Stack>
      {sleep ? <SleepLinks detail={detail} /> : many ? null : <WhenceBlock detail={detail} />}
      {waitsForTitle(detail.envelope) && <Rows><Row icon={Music} title={newTitle(detail.contract, mediaDetail(detail.contract, detail.envelope, { config: detail.config, live: detail.live }))} sub={t(detail.asked.known ? 'ux.need.newTitle.standard' : 'ux.need.newTitle.text')} to={catalogHref(detail.contract, detail.config)} /></Rows>}
      {detail.asked.typeId === 'opening_zone.facts' && <MembersBlock detail={detail} />}
      <UsersBlock detail={detail} />
      <MoreBlock detail={detail} onMore={onMore} />
    </Stack>
  </Grid>;
}

/** The link to a source that is set up but has never reported anything. */
function silentSource(detail: Detail): { to: string; manual: boolean } | null {
  const reasons = Object.values(detail.envelope?.fields ?? {}).flatMap(field => field.reasons);
  if (detail.asked.known || !reasons.length || !reasons.every(reason => reason.code === 'input_absent')) return null;
  const [source] = problemSources(reasons, detail.config, detail.id);
  const manual = asArray(detail.config?.sources).filter(isObject).find(row => row.source_id === source)?.origin === 'manual';
  return source ? { to: `/sources/devices?source_id=${encodeURIComponent(source)}`, manual } : null;
}

function SwitchedOff({ detail }: { detail: Detail }) {
  const last = useQuery({ queryKey: ['last-answer', detail.id], queryFn: () => api<HistoryPage>(historyPath('contracts', { contract_id: detail.id, limit: 1 })), retry: false });
  const at = str(last.data?.items[0]?.published_at);
  return <StateCard title={t('ux.contract.off.title')} text={at ? t('ux.contract.off.last', { when: sinceText(at, detail.now).replace(/^dem/, 'dem') }) : last.isSuccess ? t('ux.contract.off.noLast') : t('ux.contract.off.note')} note={last.isSuccess ? t('ux.contract.off.note') : undefined}>
    <ButtonLink primary to={detailHref(detail.id, undefined, '?tab=config')}>{t('ux.contract.off.action')}</ButtonLink>
  </StateCard>;
}

function SleepBlock({ detail }: { detail: Detail }) {
  const fields = detail.envelope!.fields; const value = str(fields.value?.value); const since = str(fields.since_at?.value) || detail.asked.since; const flow = flowOf(detail);
  const origin = fields.last_action_origin ?? fields.entry_origin; const because = `ux.sleep.because.${str(origin?.value)}`;
  const why = origin && ['valid', 'held'].includes(origin.status) && hasTranslation(because) ? t(because) : '';
  const began = since ? sentence(t('ux.need.why.since', { when: sinceClock(since, detail.now) })) : '';
  return <Card>
    <Hero as="h2" sub={began && why ? `${began}. ${why}` : began || why}>{t(detail.asked.known && ['awake', 'pre_sleep', 'sleep', 'waking'].includes(value) ? `ux.sleep.${value}` : 'ux.sleep.unknown')}</Hero>
    {flow && <div><TextLink to={detailHref(flow, 'details')}>{t('ux.contract.sourceLink')}</TextLink></div>}
  </Card>;
}
function SleepLinks({ detail }: { detail: Detail }) {
  const plan = wakePlanOf(detail); const { needs } = useNeeds(); const need = plan && needs.some(item => item.affects.includes(plan.name));
  const next = plan?.answer ?? (() => { const field = detail.envelope?.fields.wake_next_wake_start; return field?.value ? sentence(whenText(str(field.value), detail.now)) : t('ux.ask.unknown'); })();
  return <Rows>
    <Row icon={AlarmClock} title={t('ux.sleep.next')} sub={next} to={detailHref(detail.id, undefined, '?tab=config')} />
    {need && plan && <Row title={t('ux.sleep.why')} to={`/attention?contract=${encodeURIComponent(plan.id)}`} />}
    <Row icon={Moon} title={t('ux.sleep.bedtime')} to={detailHref(detail.id, 'bedtime')} />
  </Rows>;
}
