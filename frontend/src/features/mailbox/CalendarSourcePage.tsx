import { useState } from 'react';
import { useSearchParams } from 'react-router';
import { Actions, BackLink, ButtonLink, Card, Grid, PageHead, Row, Rows, Section } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, Input } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { ReadOnlyNotice } from '@/features/authoring/DraftBar';
import { DraftEditor } from '@/features/authoring/DraftEditor';
import { asObject, str } from '@/features/authoring/model';
import { sourceHref } from '@/features/authoring/ObjectReadLinks';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { planCalendar, validCalendarSettings } from '@/features/sources/CalendarSourceDialog';
import { t } from '@/i18n';
import { deepEqual, type JsonObject } from '@/lib/json';
import type { Registry } from '@/lib/types';
import { clockOf, daysAgo } from '@/lib/when';
import { dayAndMonth, moment, readState, tomorrow, useCalendars, useDay } from './calendar';
import { HOME } from './MailboxHome';

type Calendar = ReturnType<typeof useCalendars>['calendars'][number];

/** One calendar: how far it is read, how often, and what was read last. */
export default function CalendarSourcePage() {
  const [params] = useSearchParams();
  const { active, calendars } = useCalendars();
  const day = useDay(tomorrow());
  const source = useAuthoringSource();
  const calendar = calendars.find(item => item.id === params.get('id'));
  const back = <BackLink to={HOME}>{t('ux.mailbox.back')}</BackLink>;
  if (active.isPending || source.loading) return <>{back}<Spinner /></>;
  if (!calendar || !source.config) return <>{back}<PageHead title={t('ux.mailbox.source.gone')} sub={t('ux.mailbox.source.gone.text')} /></>;
  const missing = day.data?.status === 'unknown' && day.data.source_id === calendar.id;
  return <>
    {back}
    <PageHead title={calendar.name} sub={missing ? t('ux.mailbox.source.missing', { day: dayAndMonth(`${tomorrow()}T12:00:00`) }) : t('ux.mailbox.source.sub')} />
    <ReadOnlyNotice what={t('ux.mailbox.calendars')} />
    <Grid>
      <SourceForm key={calendar.id} calendar={calendar} config={source.config} />
      <Section title={t('ux.mailbox.source.last')}><Rows>
        <LastRead calendar={calendar} />
        <Row title={t('ux.mailbox.source.check')} sub={t('ux.mailbox.source.check.sub')} to={sourceHref(calendar.id)} />
      </Rows></Section>
    </Grid>
  </>;
}

function LastRead({ calendar }: { calendar: Calendar }) {
  const row = calendar.status;
  const state = readState(row);
  if (state === 'never') return <div className="ux-row"><span className="ux-row-main">{t('ux.mailbox.read.never')}</span></div>;
  const window = asObject(asObject(calendar.binding.adapter).window);
  const read = Date.parse(row!.fetched_at!);
  const range = t('ux.mailbox.source.range', { start: dayAndMonth(read - Number(window.past_days ?? 0) * 86_400_000), end: dayAndMonth(read + Number(window.future_days ?? 0) * 86_400_000) });
  const until = row!.expires_at;
  const sub = !until ? undefined : state !== 'old' ? t('ux.mailbox.source.until', { until: moment(until) })
    : daysAgo(until, Date.now()) === 0 ? t('ux.mailbox.source.tooOldToday', { time: clockOf(until) }) : t('ux.mailbox.source.tooOld', { until: moment(until) });
  return <Row title={range} sub={sub} />;
}

function SourceForm({ calendar, config }: { calendar: Calendar; config: Registry }) {
  const adapter = asObject(calendar.binding.adapter);
  const window = asObject(adapter.window);
  const initial = {
    past: Number(window.past_days ?? 1), future: Number(window.future_days ?? 14),
    every: Number(adapter.refresh_s ?? 900) / 60, extra: (Number(adapter.max_age_s ?? 3600) - Number(adapter.refresh_s ?? 900)) / 60,
  };
  const [values, setValues] = useState(initial);
  const [checking, setChecking] = useState(false);
  const stored = (calendar.source ?? {}) as JsonObject;
  const settings = {
    past: values.past, future: values.future, refreshMinutes: values.every, validMinutes: values.every + values.extra,
    coverageMonths: stored.calendar_coverage_months === undefined ? undefined : Number(stored.calendar_coverage_months),
    maxGapMonths: stored.calendar_max_gap_months === undefined ? undefined : Number(stored.calendar_max_gap_months),
  };
  const valid = validCalendarSettings(settings);
  const changed = !deepEqual(values, initial);
  const plan = () => planCalendar(config, str(adapter.ha_entity_id), str(stored.display_name), settings, calendar.id).config;
  const fields = [['past', 'ux.mailbox.source.past'], ['future', 'ux.mailbox.source.future'], ['every', 'ux.mailbox.source.every'], ['extra', 'ux.mailbox.source.extra']] as const;
  return <Card className="space-y-3">
    {fields.map(([key, label]) => <Field key={key} label={t(label)}>{props => <Input {...props} type="number" min={0} step={1}
      value={Number.isFinite(values[key]) ? values[key] : ''} onChange={event => setValues(current => ({ ...current, [key]: event.target.valueAsNumber }))} />}</Field>)}
    {!valid && <Notice tone="warn">{t('ux.mailbox.source.invalid')}</Notice>}
    <Actions>
      <ButtonLink to={HOME}>{t('common.cancel')}</ButtonLink>
      <Button variant="primary" disabled={!changed || !valid} disabledReason={changed ? t('ux.mailbox.source.invalid') : t('ux.sources.unchanged')} onClick={() => setChecking(true)}>{t('ux.manual.check')}</Button>
    </Actions>
    {checking && <DraftEditor title={calendar.name} base={config} input={values} dirty={changed} plan={() => ({ config: plan() })} onClose={() => setChecking(false)} onSaved={() => setChecking(false)}>
      <p>{t('ux.sources.checkSummary', { name: calendar.name })}</p>
    </DraftEditor>}
  </Card>;
}
