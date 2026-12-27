import { useState } from 'react';
import { useLocation, useSearchParams } from 'react-router';
import { BackLink, ButtonLink, Card, Grid, Hero, PageHead, Row, Rows, Section, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Spinner } from '@/components/ui/layout';
import { ReadOnlyNotice } from '@/features/authoring/DraftBar';
import { PluginId } from '@/features/contracts/PluginId';
import { usePluginIds } from '@/features/contracts/pluginIds';
import { contractTitle } from '@/features/contracts/presentation';
import { consumersOfSource } from '@/features/authoring/usage';
import { contractHref, ObjectReadBack } from '@/features/authoring/ObjectReadLinks';
import { t } from '@/i18n';
import { clockOf } from '@/lib/when';
import { useActiveRevision } from '@/lib/queries';
import { isObject } from '@/lib/json';
import { asArray } from '@/features/authoring/model';
import { CalendarSourceStatus } from '../CalendarSourceStatus';
import { acceptsAssumed, assumedHref } from './assumed';
import { agoText } from './model';
import { useSources } from './useSources';

/** One source: its answer, how old it is and what can be changed. */
export default function SourceView({ sourceId }: { sourceId: string }) {
  const { config, loading, items, current, ha, calendars, now } = useSources();
  const active = useActiveRevision();
  const pluginId = usePluginIds();
  const [params] = useSearchParams();
  const { state } = useLocation();
  const [checked, setChecked] = useState(false);
  const item = items.find(entry => entry.id === sourceId);
  // Reached from a contract or another object: the way back leads there again.
  const back = state?.objectRead === true
    ? <ObjectReadBack className="ux-text -mt-[15px] mb-2.5 text-muted max-sm:-mt-[9px]" />
    : <BackLink to="/sources/devices">{t('ux.sources.tab.mine')}</BackLink>;
  if (loading) return <>{back}<Spinner /></>;
  if (!item) return <>{back}<PageHead title={t('ux.sources.gone')} sub={t('ux.sources.gone.text')} /></>;
  // Only saved, direct links have a contract that plugins can address.
  const saved = active.data?.config;
  const contracts = asArray(saved?.contracts).filter(isObject);
  const direct = consumersOfSource(saved, sourceId).contracts;
  const entity = ha.entities.find(entry => entry.entity_id === item.entityId);
  const reachable = !!entity && !['unavailable', 'unknown'].includes(entity.current_value ?? '');
  const checkedAt = ha.dataUpdatedAt;
  const activeCalendar = item.calendar && asArray(active.data?.config?.sources).filter(isObject).some(row => row.source_id === sourceId);
  const check = async () => {
    await Promise.all([ha.refetch(), current.refetch(), ...(item.calendar ? [calendars.refetch()] : [])]);
    setChecked(true);
  };
  const deadline = item.until !== null ? t('ux.sources.until', { time: clockOf(item.until) }) : t('ux.sources.untilNext');
  const move = `/sources/move/${encodeURIComponent(sourceId)}`;
  const path = (part: string) => `/sources/${part}/${encodeURIComponent(sourceId)}`;
  return <>
    {back}
    <PageHead title={item.name} sub={[item.kind, item.room].filter(Boolean).join(' · ')} />
    <ReadOnlyNotice what={t('features.sources.SourcesPage.sources_bindings_613cff')} />
    <Grid>
      <Stack>
        <Card className="space-y-3">
          <Hero sub={item.at !== null ? <p>{t('ux.sources.lastReport', { time: clockOf(item.at) })} · {deadline}</p> : <p>{t('ux.sources.neverReported')}</p>}>{item.calendar ? item.problem ?? t('ux.sources.calendarAnswers') : item.resting ?? item.value ?? t('ux.sources.noValue')}</Hero>
          {/* One statement: what is wrong with the value, or that the device answers. Never both side by side (#345). */}
          {item.problem && !item.calendar && item.assumed !== 'refused' && <p role="status" className="text-warn">{item.problem}{item.entityId && checkedAt > 0 && !ha.isError && ` ${t('ux.sources.checkedAt', { when: agoText(checkedAt, Math.max(now, checkedAt)) })}`}</p>}
          {item.assumed === 'refused' && <p className="text-warn">{t('ux.assumed.refused')} <TextLink to={assumedHref(sourceId)}>{t('ux.assumed.decide')}</TextLink></p>}
          {item.assumed === 'accepted' && <p className="ux-small">{t('ux.assumed.accepted')}</p>}
          {item.entityId && checkedAt > 0 && !ha.isError && (!item.problem || item.calendar || item.assumed === 'refused') && <p role="status" className={reachable ? 'text-ok' : 'text-warn'}>{t(reachable ? 'ux.sources.reachable' : 'ux.sources.unreachable')} · {t('ux.sources.checked', { when: agoText(checkedAt, Math.max(now, checkedAt)) })}</p>}
          {item.entityId && ha.isError && <p role="alert" className="text-warn">{t('ux.sources.checkFailed')}</p>}
          {item.manual
            ? <ButtonLink primary to={path('manual')}>{t('ux.sources.enter')}</ButtonLink>
            : <Button variant="primary" disabled={ha.isFetching || current.isFetching} onClick={() => void check()}>{t('ux.sources.check')}</Button>}
          {checked && !item.entityId && !item.manual && <p role="status" className="ux-small">{t('ux.sources.reloaded')}</p>}
        </Card>
        {activeCalendar && <CalendarSourceStatus sourceId={sourceId} config={active.data?.config} focus={params.get('panel') === 'calendar'} />}
        <Rows>
          {!item.manual && !item.calendar && <Row title={t('ux.sources.howLong')} to={`/sources/freshness/source/${encodeURIComponent(sourceId)}`} />}
          {item.contracts.length > 0
            ? <Row title={item.contracts.length === 1 ? t('ux.sources.linkedOne', { name: item.contracts[0]!.name }) : t('ux.sources.linkedMany', { count: item.contracts.length })} to={path('link')} />
            : <Row title={t('ux.sources.linkedNone')} to={path('link')} />}
          <Row title={t('ux.sources.needs')} to={path('needs')} />
        </Rows>
        {direct.length > 0 && <Section title={t('alpha7.nav.contracts')}>
          {direct.map(key => {
            const id = pluginId(key);
            const name = contractTitle(contracts.find(row => row.contract_id === key), key);
            return <Card key={key}>
              <TextLink to={contractHref(key)}>{name}</TextLink>
              {id && <PluginId key={id} id={id} />}
            </Card>;
          })}
        </Section>}
      </Stack>
      <Section title={t('ux.sources.change')}>
        <Rows>
          <Row title={t('ux.rooms.row')} sub={item.room ?? t('alpha9.room.none')} to={`/sources/rooms?id=${encodeURIComponent(sourceId)}`} />
          {item.entityId && !!config && <Row title={t('ux.sources.reconnect')} sub={t('ux.sources.reconnect.sub')} to={path('device')} />}
          {!item.manual && !item.calendar && <Row title={t('ux.sources.otherKind')} sub={t('ux.sources.otherKind.sub')} to={move} />}
          {item.entityId && !item.calendar && !!config && <Row title={t('ux.assumed.title')} sub={t(acceptsAssumed(config, sourceId) ? 'ux.assumed.row.on' : 'ux.assumed.row.off')} to={assumedHref(sourceId)} />}
          <Row title={t('ux.sources.edit')} to={path('edit')} />
        </Rows>
      </Section>
    </Grid>
  </>;
}
