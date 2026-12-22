import { Search } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router';
import { StateCard } from '@/components/StateCard';
import { columns, useArrangement } from '@/components/blockOrder';
import { ButtonLink, Grid, PageHead, SearchField, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Notice } from '@/components/ui/layout';
import { needTitle, type NeedItem } from '@/features/attention/attention';
import { NeedsYou } from '@/features/attention/NeedsYou';
import { useNeeds } from '@/features/attention/useNeeds';
import { SleepUpgrade } from '@/features/contracts/SleepUpgrade';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { useOutage } from '@/lib/outage';
import { clockOf, whenText } from '@/lib/when';
import { DayPhaseBlock, HappenedBlock, OVERVIEW_BLOCKS, OVERVIEW_VIEW, RightNowBlock } from './blocks';

function OverviewSearch() {
  const navigate = useNavigate(); const [text, setText] = useState('');
  return <form role="search" className="ux-wide w-[290px]" onSubmit={event => { event.preventDefault(); navigate(`/contracts/list/all${text.trim() ? `?q=${encodeURIComponent(text.trim())}` : '?focus=search'}`); }}>
    <SearchField label={t('ux.search.what')} value={text} onChange={event => setText(event.target.value)} />
  </form>;
}

/** Decisions that wait for the person. Package 6 (#309) fills this list; the place, the count and the order are ready. */
const WAITING: NeedItem[] = [];

export function OverviewPage() {
  const { needs, asked, now, live, pending, error, empty } = useNeeds();
  const { arrangement } = useArrangement(OVERVIEW_VIEW, OVERVIEW_BLOCKS);
  const [lastState, setLastState] = useState(false);
  const outage = useOutage(live); const checking = outage === 'checking';
  const count = needs.length + WAITING.length;

  if (empty) return <>
    <PageHead title={t('alpha7.nav.overview')} />
    <StateCard title={t('ux.state.empty.title')} text={t('ux.state.empty.text')} note={t('ux.state.empty.note')}>
      <ButtonLink primary to="/contracts/list/all?new=1">{t('ux.state.empty.action')}</ButtonLink><ButtonLink to="/import-export">{t('ux.state.empty.import')}</ButtonLink>
    </StateCard>
  </>;

  const blocks: Record<string, ReactNode> = { contracts: <RightNowBlock asked={asked} pending={pending} />, dayphase: <DayPhaseBlock />, events: <HappenedBlock now={now} /> };
  const known = live.lastEventAt;
  const missing = asked.filter(item => item.enabled && live.contracts !== null && !live.contracts[item.id]).length;
  // A lost connection is said once and first; the last confirmed answers stay below it, marked with their time.
  const first = <>
    {outage !== 'none' ? <StateCard live kind={checking ? 'wait' : 'info'} title={t(checking ? 'ux.state.checking.title' : 'ux.state.offline.title')} text={checking ? t('ux.state.checking.text') : known ? t('ux.state.offline.last', { when: whenText(known, now) }) : t('ux.state.offline.never')} note={t(checking ? 'ux.state.checking.note' : 'ux.state.offline.note')}>
      {!checking && <ButtonLink primary to="/settings/system">{t('ux.day.unknown.status')}</ButtonLink>}
      {live.contracts && <Button variant={checking ? 'primary' : 'secondary'} aria-expanded={lastState} onClick={() => setLastState(!lastState)}>{t(lastState ? 'ux.state.checking.hide' : 'ux.state.checking.action')}</Button>}
    </StateCard> : !live.stale && <NeedsYou items={needs} waiting={WAITING} />}
    {error && <Notice tone="bad">{describeError(error)}</Notice>}
    <SleepUpgrade />
  </>;
  const showBlocks = outage === 'none' || lastState;
  const hasFirst = outage !== 'none' || !live.stale && count > 0 || !!error || !!live.service?.sleep_upgrade;
  const parts = columns(arrangement);
  return <>
    <PageHead title={live.stale ? t('alpha7.nav.overview') : needTitle(count)} action={outage === 'none' && <OverviewSearch />}
      sub={live.stale ? lastState && known ? t('ux.need.lastState', { when: whenText(known, now) }) : undefined : [count ? t('ux.need.rest') : missing ? t('ux.need.missing', { count: missing }) : '', t('ux.need.asOf', { time: clockOf(now) })].filter(Boolean).join(' ')} />
    {!showBlocks ? <Stack>{first}</Stack> : <Stack>
      {hasFirst && typeof parts[0] === 'string' && <Stack>{first}</Stack>}
      {parts.map((part, index) => typeof part === 'string' ? <div key={part} data-block={part}>{blocks[part]}</div>
        : <Grid key={part.flat().join('-')}>
          <Stack>{index === 0 && hasFirst && first}{index === 0 && <div className="ux-narrow"><TextLink icon={Search} to="/contracts/list/all?focus=search">{t('ux.search.contract')}</TextLink></div>}{part[0].map(id => <div key={id} data-block={id}>{blocks[id]}</div>)}</Stack>
          <Stack>{part[1].map(id => <div key={id} data-block={id}>{blocks[id]}</div>)}</Stack>
        </Grid>)}
    </Stack>}
  </>;
}
