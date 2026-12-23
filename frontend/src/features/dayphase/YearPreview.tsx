import { useQueries } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router';
import { Actions, BackLink, ButtonLink, Card, Grid, Hero, PageHead, Row, Rows, Section, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, Input, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { patchObject } from '@/features/authoring/ObjectActions';
import { DraftEditor, useEditorBase } from '@/features/authoring/DraftEditor';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { formatNumber } from '@/components/field/model';
import { phaseName } from './names';
import { SEASON_DAYS, dayName, shortMonth } from './dates';
import { DayLegend, MiniDayBar } from './DayBar';
import { useWeights } from './EditTimes';
import { PHASE_IDS, clockOf, draftKey, draftStore, numbers, phaseOf, wallClock, type Form, type Plan, type Weights, type YearReport } from './model';
import { dayQuery, useYearReport } from './useDay';

const dateLink = (date: string) => `/day-phase/date?date=${date}`;
const localMinutes = (iso: string) => { const [hours, minutes] = clockOf(iso).split(':').map(Number); return hours! * 60 + minutes!; };
const clockText = (minutes: number) => { const text = wallClock(minutes); return t('ux.time.clock', { time: text.slice(0, 5) }) + text.slice(5); };

function MonthBars({ year, parameters }: { year: number; parameters: Record<string, number> }) {
  const plans = useQueries({ queries: Array.from({ length: 12 }, (_, month) => ({ ...dayQuery(`${year}-${String(month + 1).padStart(2, '0')}-01`, parameters), staleTime: Infinity })) });
  const ready = plans.flatMap(plan => plan.data?.available ? [plan.data] : []);
  if (!ready.length && plans.some(plan => plan.error)) return <p className="text-bad">{t('ux.year.barsMissing')}</p>;
  const starts = ready.map(plan => localMinutes(plan.phases[0]!.start)); const first = Math.min(...starts); const spread = Math.max(...starts) - first;
  // Every month has its line from the start: nothing below moves away under the finger while the answers arrive.
  return <ul className="space-y-2" aria-busy={plans.some(plan => plan.isPending) || undefined}>{plans.map(({ data: plan, isPending }, month) => plan?.available ? <li key={month} className="flex items-center gap-2">
    <span className="ux-small w-[78px] shrink-0">{shortMonth(plan.date)} {clockOf(plan.phases[0]!.start)}</span>
    <div className="min-w-0 flex-1" style={{ paddingRight: `${spread / 14.4}%` }}><MiniDayBar plan={plan} thin offset={`${(localMinutes(plan.phases[0]!.start) - first) / 14.4}%`} /></div>
  </li> : isPending ? <li key={month} className="flex items-center gap-2" data-waiting><span className="ux-small w-[78px] shrink-0">{shortMonth(`${year}-${String(month + 1).padStart(2, '0')}-01`)} …</span></li> : null)}</ul>;
}

function PhaseExtremes({ report }: { report: YearReport }) {
  const [phase, setPhase] = useState<string>(PHASE_IDS[0]);
  const row = report.phases.find(item => item.phase === phase);
  return <Card className="space-y-3.5">
    <Field label={t('dayphase.share.phase')}>{props => <Select {...props} value={phase} onChange={event => setPhase(event.target.value)}>{PHASE_IDS.map(id => <option key={id} value={id}>{phaseName(id)}</option>)}</Select>}</Field>
    {row && <div className="ux-rows -mx-[22px] !-mb-[22px] border-t border-line max-sm:-mx-[15px] max-sm:!-mb-[15px]">{(['earliest', 'latest', 'shortest', 'longest'] as const).map(key => <Row key={key} to={dateLink(row[key].date)} title={t(`dayphase.year.${key}`)} sub={dayName(row[key].date)} value={key === 'earliest' || key === 'latest' ? clockText(row[key].value) : t('dayphase.minutes', { value: Math.round(row[key].value) })} />)}</div>}
  </Card>;
}

/** Before and after on the four reference days; only what really changes is listed. */
function changesOn(before: Plan, after: Plan) {
  return before.phases.flatMap((old, index) => {
    const next = after.phases[index]!; const title = t('ux.year.change', { day: dayName(before.date), phase: phaseName(old.phase) });
    if (clockOf(old.start) !== clockOf(next.start)) return [{ title, value: t('ux.year.changeStart', { old: clockOf(old.start), next: clockOf(next.start) }) }];
    const [oldMinutes, newMinutes] = [Math.round(old.minutes), Math.round(next.minutes)];
    return oldMinutes !== newMinutes ? [{ title, value: t('ux.year.changeLength', { old: oldMinutes, next: newMinutes }) }] : [];
  });
}

function YearChanges({ id, parameters, year, values, standard, saved, days, onClose }: { id: string; parameters: Record<string, unknown>; year: number; values: Weights; standard: Weights; saved: Weights; days: number; onClose: () => void }) {
  const base = useEditorBase();
  const differs = (left: Weights, right: Weights, name: string) => draftKey({ [name]: left[name]! }) !== draftKey({ [name]: right[name]! });
  const own = Object.keys(standard).filter(name => differs(values, standard, name));
  const next = { ...Object.fromEntries(Object.entries(parameters).filter(([name]) => !/^(summer|transition|winter)_\d+$/.test(name))), ...numbers(Object.fromEntries(own.map(name => [name, values[name]!]))) };
  const weights = Object.keys(standard).filter(name => differs(values, saved, name));
  const dates = SEASON_DAYS.map(day => `${year}-${day}`);
  const plans = useQueries({ queries: [saved, values].flatMap(set => dates.map(date => ({ ...dayQuery(date, numbers(set)), staleTime: Infinity }))) });
  const rows = dates.flatMap((_, index) => { const [before, after] = [plans[index]?.data, plans[index + dates.length]?.data]; return before?.available && after?.available ? changesOn(before, after) : []; });
  return <DraftEditor title={t('ux.year.changes')} description={t('ux.year.changesHint', { count: days })} base={base} input={values} dirty={weights.length > 0} ready={weights.length > 0} onClose={onClose} onSaved={() => draftStore.reset()}
    plan={() => ({ config: patchObject(base, 'contracts', 'contract_id', id, { parameters: next as never }) })}>
    <div className="space-y-3.5">
      {plans.some(plan => plan.isPending) ? <Spinner /> : rows.length ? <Rows>{rows.map(row => <Row key={row.title} title={row.title} sub={row.value} />)}</Rows> : <p>{t('ux.year.changesNone')}</p>}
      <details><summary className="ux-text">{t('ux.year.parts', { count: weights.length })}</summary><ul className="space-y-1 text-sm">{weights.map(name => { const [form, index] = name.split('_') as [Form, string]; return <li key={name}>{t('dayphase.save.row', { phase: phaseName(phaseOf(form, Number(index)).phase), form: t(`dayphase.form.${form}`), old: saved[name], new: values[name] })}</li>; })}</ul></details>
    </div>
  </DraftEditor>;
}

/** Too short or incomplete: one phase, one day and the way to the spot. The whole year stays locked. */
function Problems({ report }: { report: YearReport }) {
  const [all, setAll] = useState(false);
  const worst = report.problems.slice(0, all ? undefined : 1);
  return <Section title={t('ux.year.short')}><Card note className="space-y-3">
    <p className="ux-small">{t(report.problem_count === 1 ? 'ux.year.shortHintOne' : 'ux.year.shortHint', { minimum: report.minimum_minutes, count: report.problem_count })}</p>
    {worst.map(item => <p key={item.date + item.phase}>{t('dayphase.year.problem', { date: dayName(item.date), phase: t(`ux.phase.the.${item.phase}`), minutes: formatNumber(Math.floor(item.minutes)) })}</p>)}
    <Actions><ButtonLink primary to="/day-phase/edit">{t('dayphase.year.toEdit')}</ButtonLink>{report.problems.length > 1 && <Button aria-expanded={all} onClick={() => setAll(value => !value)}>{t(all ? 'ux.year.lessProblems' : 'ux.year.allProblems')}</Button>}<Button disabled>{t('ux.year.apply')}</Button></Actions>
  </Card></Section>;
}

export function YearPreview() {
  const { contract, plan, standard, saved, values, invalid, dirty } = useWeights();
  const [params, setParams] = useSearchParams();
  const today = new Date().getFullYear();
  const asked = Number(params.get('year'));
  const year = Number.isInteger(asked) && asked >= 1990 && asked <= 2100 ? asked : today;
  const [typed, setTyped] = useState(String(year));
  const [comparing, setComparing] = useState(false);
  const parameters = values && !invalid ? numbers(values) : {};
  const report = useYearReport(year, parameters, !!values && !invalid && plan.data?.available === true);
  const key = values ? draftKey(values) : '';
  useEffect(() => { if (report.data && !report.isPlaceholderData && key) draftStore.check({ key, report: report.data }); }, [report.data, report.isPlaceholderData, key]);
  const head = (sub?: string) => <><BackLink to="/day-phase">{t('ux.day.card')}</BackLink><PageHead title={t('nav.yearPreview')} sub={sub} /></>;
  if (contract.loading || plan.isPending) return <>{head()}<Card><Spinner /></Card></>;
  if (plan.error) return <>{head()}<Notice tone="bad">{describeError(plan.error)}</Notice></>;
  if (!plan.data?.available || !standard || !values || !saved) return <>{head()}<Notice tone="warn">{t('dayphase.noSite')}</Notice></>;
  if (invalid) return <>{head()}<Card note><p>{t('dayphase.part.positive')}</p><Actions><ButtonLink primary to="/day-phase/edit">{t('dayphase.year.toEdit')}</ButtonLink></Actions></Card></>;
  const data = report.data;
  const applyYear = () => { if (/^\d{4}$/.test(typed)) setParams({ year: typed }, { replace: true }); };
  const jump = (date: string) => <ButtonLink key={date} to={dateLink(date)} className="!rounded-[30px]">{dayName(date)}</ButtonLink>;
  return <>{head(data ? t(dirty ? 'ux.year.subDraft' : 'ux.year.sub', { year, count: data.days }) : String(year))}<Stack>
    {report.isPending && <Card><p role="status">{t('ux.year.running')}</p><Spinner /></Card>}
    {report.error && <Card note><p role="alert">{t('dayphase.year.error', { reason: describeError(report.error) })}</p><Actions><Button variant="primary" onClick={() => void report.refetch()}>{t('ux.retry')}</Button></Actions></Card>}
    {data && !data.ok && <Problems report={data} />}
    {data && <Grid>
      <Stack><Card>
        <Hero sub={t('ux.year.months')}>{t('ux.year.hero', { count: data.days })}</Hero>
        <MonthBars year={year} parameters={parameters} />
        <DayLegend />
        <Actions><ButtonLink to="/day-phase/edit">{t('dayphase.change')}</ButtonLink>{dirty && data.ok && <Button variant="primary" disabled={!contract.id} disabledReason={t('dayphase.noContract')} onClick={() => setComparing(true)}>{t('ux.year.review')}</Button>}</Actions>
        {data.ok && <p className="ux-small">{t('dayphase.year.ok', { minimum: data.minimum_minutes })}</p>}
      </Card></Stack>
      <Stack>
        <PhaseExtremes report={data} />
        <Section title={t('ux.year.seasons')}><Actions>{SEASON_DAYS.map(day => jump(`${year}-${day}`))}</Actions></Section>
        {data.clock_changes.length > 0 && <Section title={t('ux.year.clock')}><Actions>{data.clock_changes.map(jump)}</Actions></Section>}
        <Rows><Row to="/day-phase/date" title={t('ux.year.otherDate')} />
          <form className="ux-row" onSubmit={event => { event.preventDefault(); applyYear(); }}><label className="flex min-w-0 flex-1 items-center gap-3"><span className="flex-1">{t('ux.year.other')}</span><Input inputMode="numeric" value={typed} maxLength={4} onChange={event => setTyped(event.target.value)} className="w-[86px]" /></label><Button type="submit">{t('ux.show')}</Button></form>
        </Rows>
      </Stack>
    </Grid>}
    {!data && <TextLink to="/day-phase/edit">{t('dayphase.change')}</TextLink>}
  </Stack>
  {comparing && data && <YearChanges id={contract.id} parameters={contract.parameters} year={year} values={values} standard={standard} saved={saved} days={data.days} onClose={() => setComparing(false)} />}</>;
}
