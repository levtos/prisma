import { useQuery } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import { Link, useLocation } from 'react-router';
import { FieldControl } from '@/components/field/FieldControl';
import { Mask } from '@/components/field/mask';
import { formatNumber, validateAll, type FieldValue } from '@/components/field/model';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/dialog';
import { Notice, PageHeader, Panel, Spinner } from '@/components/ui/layout';
import { DraftEditor, useEditorBase } from '@/features/authoring/DraftEditor';
import { patchObject } from '@/features/authoring/ObjectActions';
import { asArray, asObject, str } from '@/features/authoring/model';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';
import { isObject } from '@/lib/json';
import { useLive } from '@/lib/live-context';
import { useActiveExport } from '@/lib/queries';
import { cn } from '@/lib/utils';
import { FORMS, clockOf, dateOf, draftKey, draftStore, numbers, phaseOf, standardWeights, useDraft, wallClock, weightFields, weightName, type Form, type Plan, type Weights, type YearReport } from './model';

const post = <T,>(body: unknown) => api<T>('day-phase/plan', { method: 'POST', body });
const phaseLabel = (phase: string) => t(`dayphase.phase.${phase}`);

/** The day-phase contract and the weights saved in it. */
function useDayPhase() {
  const config = useActiveExport();
  const contract = asArray(config.data?.contracts).filter(isObject).find(row => row.type_id === 'day.phase' && row.enabled !== false);
  const saved = useMemo(() => numbers(Object.fromEntries(Object.entries(asObject(contract?.parameters)).filter(([name]) => /^(summer|transition|winter)_\d+$/.test(name)).map(([name, value]) => [name, String(value)]))), [contract]);
  return { loading: config.isPending, id: contract ? str(contract.contract_id) : '', parameters: asObject(contract?.parameters), saved };
}

function usePlan(date: string, parameters: Record<string, number>) {
  return useQuery({ queryKey: ['day-phase', 'plan', date, JSON.stringify(parameters)], queryFn: () => post<Plan>({ kind: 'day', ...(date ? { date } : {}), parameters }) });
}

function Today({ id, saved }: { id: string; saved: Record<string, number> }) {
  const [date, setDate] = useState('');
  const [why, setWhy] = useState(false);
  const plan = usePlan(date, saved);
  const live = useLive().contracts?.[id];
  const value = (field: string) => { const item = live?.fields?.[field] as { status?: string; value?: unknown } | undefined; return item?.status === 'known' || item?.status === undefined ? item?.value : undefined; };
  const now = typeof value('value') === 'string' ? String(value('value')) : '';
  const clock = (iso: unknown) => typeof iso === 'string' ? new Intl.DateTimeFormat('de-DE', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Berlin' }).format(new Date(iso)) : '—';
  const data = plan.data;
  const seen = new Map<string, number>();
  const duplicated = new Set((data?.phases ?? []).map(row => clockOf(row.start)).filter((time, index, all) => all.indexOf(time) !== index));
  return <div className="space-y-5">
    <Panel className="space-y-1 p-4">
      <p className="text-lg font-semibold">{now ? t('dayphase.now', { main: t(`dayphase.main.${String(value('main') ?? 'day')}`), phase: phaseLabel(now) }) : t('dayphase.unknown')}</p>
      {now ? <p className="text-sm text-muted">{t('dayphase.since', { start: clock(value('start')), end: clock(value('end')) })}</p> : <p className="text-sm text-muted">{t('dayphase.unknown.hint')}</p>}
      <div className="flex flex-wrap gap-2 pt-2">
        <Button aria-expanded={why} onClick={() => setWhy(open => !open)}>{t('dayphase.why')}</Button>
        <Link to="/day-phase/edit" className="inline-flex min-h-9 items-center rounded-[var(--radius)] border border-line px-3 text-sm">{t('dayphase.change')}</Link>
        <Link to="/day-phase/year" className="inline-flex min-h-9 items-center rounded-[var(--radius)] border border-line px-3 text-sm">{t('dayphase.preview')}</Link>
      </div>
      {why && <div className="pt-3 text-sm"><h2 className="font-medium">{t('dayphase.why.title')}</h2><p className="text-muted">{t('dayphase.why.text')}</p></div>}
    </Panel>
    <div className="flex flex-wrap items-end gap-3">
      <label className="flex flex-col gap-1 text-sm font-medium">{t('dayphase.day')}
        <input type="date" value={date} onChange={event => setDate(event.target.value)} aria-describedby="day-help" className="min-h-11 rounded-[var(--radius)] border border-line-strong bg-transparent px-2" />
      </label>
      {date && <Button onClick={() => setDate('')}>{t('dayphase.day.reset')}</Button>}
      <p id="day-help" className="text-sm text-muted">{t('dayphase.day.help')}</p>
    </div>
    {plan.isPending ? <Spinner /> : plan.error ? <Notice tone="bad">{describeError(plan.error)}</Notice> : data && !data.available ? <Notice tone="warn">{t('dayphase.noSite')}</Notice> : data && <section aria-labelledby="bar-title" className="space-y-2">
      <h2 id="bar-title" className="text-sm font-semibold">{t('dayphase.bar')}</h2>
      <p className="text-sm text-muted">{t('dayphase.sun', { rise: clockOf(data.sunrise), set: clockOf(data.sunset) })}</p>
      <ol className="grid list-none gap-1 p-0 sm:grid-cols-2 xl:grid-cols-3">
        {data.phases.map(row => {
          const time = clockOf(row.start);
          const nth = duplicated.has(time) ? (seen.set(time, (seen.get(time) ?? 0) + 1), seen.get(time)) : 0;
          const current = !date && row.phase === now;
          return <li key={row.index} aria-current={current ? 'true' : undefined} className={cn('rounded-[var(--radius)] border px-3 py-2 text-sm', current ? 'border-accent bg-accent/10 font-medium' : 'border-line')}>
            <span className="font-medium">{phaseLabel(row.phase)}</span>{current && <span> · {t('dayphase.bar.current')}</span>}
            <br /><span className="text-muted">{time}{dateOf(row.start) !== data.date && ` ${t('dayphase.nextDay')}`}{nth ? t('dayphase.nth', { label: t(nth === 1 ? 'dayphase.first' : 'dayphase.second') }) : ''} – {clockOf(row.end)} · {t('dayphase.minutes', { value: Math.round(row.minutes) })}</span>
          </li>;
        })}
      </ol>
    </section>}
  </div>;
}

function SaveDialog({ id, parameters, values, standard, saved, onClose }: { id: string; parameters: Record<string, unknown>; values: Weights; standard: Weights; saved: Weights; onClose: () => void }) {
  const base = useEditorBase();
  const changed = Object.keys(standard).filter(name => draftKey({ [name]: values[name]! }) !== draftKey({ [name]: standard[name]! }));
  const next = { ...Object.fromEntries(Object.entries(parameters).filter(([name]) => !/^(summer|transition|winter)_\d+$/.test(name))), ...numbers(Object.fromEntries(changed.map(name => [name, values[name]!]))) };
  const rows = Object.keys(standard).filter(name => draftKey({ [name]: values[name]! }) !== draftKey({ [name]: saved[name]! }));
  return <DraftEditor title={t('dayphase.save.title')} description={t('dayphase.save.text')} base={base} input={values} dirty={rows.length > 0} ready={rows.length > 0} onClose={onClose} onSaved={() => draftStore.reset()}
    plan={() => ({ config: patchObject(base, 'contracts', 'contract_id', id, { parameters: next as never }) })}>
    {rows.length ? <ul className="list-disc space-y-1 pl-5 text-sm">{rows.map(name => { const [form, index] = name.split('_') as [Form, string]; return <li key={name}>{t('dayphase.save.row', { phase: phaseLabel(phaseOf(form, Number(index)).phase), form: t(`dayphase.form.${form}`), old: saved[name], new: values[name] })}</li>; })}</ul> : <p>{t('dayphase.save.none')}</p>}
  </DraftEditor>;
}

function Edit({ id, parameters, savedNumbers }: { id: string; parameters: Record<string, unknown>; savedNumbers: Record<string, number> }) {
  const plan = usePlan('', savedNumbers);
  const draft = useDraft();
  const [form, setForm] = useState<Form>('summer');
  const [restore, setRestore] = useState(false);
  const [discard, setDiscard] = useState(false);
  const [save, setSave] = useState(false);
  const [token, setToken] = useState(0);
  const standard = useMemo(() => plan.data?.standard ? standardWeights(plan.data.standard) : null, [plan.data]);
  const saved = useMemo<Weights | null>(() => standard && { ...standard, ...Object.fromEntries(Object.entries(savedNumbers).map(([name, value]) => [name, formatNumber(value)])) }, [standard, savedNumbers]);
  if (plan.isPending) return <Spinner />;
  if (plan.error) return <Notice tone="bad">{describeError(plan.error)}</Notice>;
  if (!plan.data?.available || !standard || !saved) return <Notice tone="warn">{t('dayphase.noSite')}</Notice>;
  const values = draft.values ?? saved;
  const all = FORMS.flatMap(entry => weightFields(entry, standard));
  const errors = validateAll(all, values);
  const shown = weightFields(form, standard);
  const otherErrors = all.some(field => errors[field.name]?.length && !shown.some(item => item.name === field.name));
  const dirty = draftKey(values) !== draftKey(saved);
  const checked = draft.checked && draft.checked.key === draftKey(values) ? draft.checked.report : null;
  const invalid = Object.keys(errors).length > 0;
  const change = (name: string, value: FieldValue) => draftStore.set({ ...values, [name]: String(value) });
  const total = (daytime: boolean) => shown.reduce((sum, field, index) => sum + (phaseOf(form, index).daytime === daytime ? Number(String(values[field.name]).replace(',', '.')) || 0 : 0), 0);
  const share = (index: number) => { const sum = total(phaseOf(form, index).daytime); const own = Number(String(values[weightName(form, index)]).replace(',', '.')); return sum > 0 && own > 0 ? `${formatNumber(Math.round(own * 1000 / sum) / 10)} %` : '—'; };
  return <div className="space-y-4">
    <p className="text-sm text-muted">{t('dayphase.edit.intro')} {t('dayphase.edit.range')}</p>
    <div role="group" aria-label={t('dayphase.forms')} className="flex flex-wrap gap-2">
      {FORMS.map(entry => <Button key={entry} aria-pressed={form === entry} variant={form === entry ? 'primary' : 'secondary'} onClick={() => setForm(entry)}>{t(`dayphase.form.${entry}`)}</Button>)}
    </div>
    {otherErrors && <Notice tone="warn">{t('dayphase.otherErrors')}</Notice>}
    <Mask fields={shown} values={values} errors={errors} onChange={change} focusErrorToken={token} />
    <section aria-labelledby="share-title"><h2 id="share-title" className="mb-1 text-sm font-semibold">{t('dayphase.share.title')} · {t(`dayphase.form.${form}`)}</h2>
      <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr><th scope="col" className="py-1 pr-3">{t('dayphase.share.phase')}</th><th scope="col" className="py-1 pr-3">{t('dayphase.share.parts')}</th><th scope="col" className="py-1">{t('dayphase.share.share')}</th></tr></thead>
        <tbody>{shown.map((field, index) => <tr key={field.name} className="border-t border-line"><th scope="row" className="py-1 pr-3 font-normal">{phaseLabel(phaseOf(form, index).phase)} <span className="text-muted">({t(phaseOf(form, index).daytime ? 'dayphase.section.day' : 'dayphase.section.night')})</span></th><td className="py-1 pr-3">{values[field.name]}</td><td className="py-1">{share(index)}</td></tr>)}</tbody></table></div>
    </section>
    {dirty && !checked && !invalid && <Notice>{t('dayphase.needsCheck')}</Notice>}
    {checked && (checked.ok ? <Notice tone="ok">{t('dayphase.checked', { year: checked.year })}</Notice> : <Notice tone="bad">{t('dayphase.saveBlocked')}</Notice>)}
    <div className="flex flex-wrap gap-2">
      <Link to="/day-phase/year" onClick={event => { if (invalid) { event.preventDefault(); setToken(count => count + 1); } }} className="inline-flex min-h-9 items-center rounded-[var(--radius)] border border-line px-3 text-sm">{t('dayphase.checkYear')}</Link>
      <Button onClick={() => setRestore(true)}>{t('dayphase.restore')}</Button>
      <Button disabled={!dirty} onClick={() => setDiscard(true)}>{t('dayphase.discard')}</Button>
      <Button variant="primary" disabled={!dirty || !id} onClick={() => invalid ? setToken(count => count + 1) : setSave(true)} disabledReason={!id ? t('dayphase.noContract') : !dirty ? t('dayphase.save.none') : undefined}>{t('dayphase.review')}</Button>
    </div>
    {save && !invalid && checked?.ok && <SaveDialog id={id} parameters={parameters} values={values} standard={standard} saved={saved} onClose={() => setSave(false)} />}
    {save && !(checked?.ok && !invalid) && <Notice tone="warn">{t('dayphase.needsCheck')}</Notice>}
    <ConfirmDialog open={restore} onOpenChange={setRestore} title={t('dayphase.restore.title')} description={t('dayphase.restore.text')} confirmLabel={t('dayphase.restore')} onConfirm={() => { draftStore.set({ ...standard }); setRestore(false); }} />
    <ConfirmDialog open={discard} onOpenChange={setDiscard} title={t('dayphase.discard.title')} description={t('dayphase.discard.text')} confirmLabel={t('dayphase.discard')} tone="danger" onConfirm={() => { draftStore.reset(); setDiscard(false); }} />
  </div>;
}

function Year({ savedNumbers }: { savedNumbers: Record<string, number> }) {
  const plan = usePlan('', savedNumbers);
  const draft = useDraft();
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [day, setDay] = useState('');
  const standard = plan.data?.standard ? standardWeights(plan.data.standard) : null;
  const values = draft.values ?? (standard && { ...standard, ...Object.fromEntries(Object.entries(savedNumbers).map(([name, value]) => [name, formatNumber(value)])) });
  const key = values ? draftKey(values) : '';
  const report: YearReport | null = draft.checked && draft.checked.key === key ? draft.checked.report : null;
  const [lastShown, setLastShown] = useState<YearReport | null>(null);
  useEffect(() => { if (report) setLastShown(report); }, [report]);
  const shown = report ?? lastShown;
  const dayPlan = usePlan(day, values ? numbers(values) : savedNumbers);
  if (plan.isPending) return <Spinner />;
  if (!plan.data?.available || !standard || !values) return <Notice tone="warn">{t('dayphase.noSite')}</Notice>;
  const invalid = Object.keys(validateAll(FORMS.flatMap(form => weightFields(form, standard)), values)).length > 0;
  const run = async () => {
    setBusy(true); setError('');
    try {
      const result = await post<YearReport>({ kind: 'year', year: Number(year), parameters: numbers(values) });
      draftStore.check({ key, report: result });
    } catch (caught) { setError(t('dayphase.year.error', { reason: describeError(caught) })); } finally { setBusy(false); }
  };
  const stichtage = [[`${year}-03-21`, 'spring'], [`${year}-06-21`, 'summer'], [`${year}-09-23`, 'autumn'], [`${year}-12-21`, 'winter']] as const;
  const extreme = (item: { date: string; value: number }, minutes = false) => t('dayphase.year.at', { value: minutes ? t('dayphase.minutes', { value: Math.round(item.value) }) : wallClock(item.value), date: item.date.split('-').reverse().join('.') });
  return <div className="space-y-4">
    <h2 className="text-base font-semibold">{t('dayphase.year.title')}</h2>
    {draft.values && <p className="text-sm text-muted">{t('dayphase.year.draftNote')}</p>}
    <div className="flex flex-wrap items-end gap-3">
      <div className="w-32"><FieldControl model={{ name: 'year', kind: 'integer', label: t('dayphase.year.field'), help: t('dayphase.year.help'), minimum: 1990, maximum: 2100, required: true }} value={year} onChange={value => setYear(String(value))} /></div>
      <Button variant="primary" disabled={busy || invalid || !/^\d{4}$/.test(year)} onClick={() => void run()}>{busy ? t('dayphase.year.running') : t('dayphase.year.run')}</Button>
    </div>
    {error && <Notice tone="bad">{error}</Notice>}
    {!shown && !error && <p className="text-sm text-muted">{t('dayphase.year.none')}</p>}
    {shown && <section aria-live="polite" className="space-y-3">
      <p className="font-medium">{t('dayphase.year.result', { year: shown.year, days: shown.days })}</p>
      {shown.ok ? <Notice tone="ok">{t('dayphase.year.ok', { minimum: shown.minimum_minutes })}</Notice> : <Notice tone="bad" title={t('dayphase.year.problems', { count: shown.problem_count, minimum: shown.minimum_minutes })}>
        <ul className="list-disc pl-5">{shown.problems.slice(0, 5).map(item => <li key={item.date + item.phase}>{t('dayphase.year.problem', { date: item.date.split('-').reverse().join('.'), phase: phaseLabel(item.phase), minutes: formatNumber(item.minutes) })}</li>)}</ul></Notice>}
      <div className="overflow-x-auto"><table className="w-full min-w-[34rem] text-left text-sm"><caption className="sr-only">{t('dayphase.year.table')}</caption>
        <thead><tr><th scope="col" className="py-1 pr-3">{t('dayphase.share.phase')}</th><th scope="col" className="py-1 pr-3">{t('dayphase.year.earliest')}</th><th scope="col" className="py-1 pr-3">{t('dayphase.year.latest')}</th><th scope="col" className="py-1 pr-3">{t('dayphase.year.shortest')}</th><th scope="col" className="py-1">{t('dayphase.year.longest')}</th></tr></thead>
        <tbody>{shown.phases.map(row => <tr key={row.phase} className="border-t border-line"><th scope="row" className="py-1 pr-3 font-normal">{phaseLabel(row.phase)}</th><td className="py-1 pr-3">{extreme(row.earliest)}</td><td className="py-1 pr-3">{extreme(row.latest)}</td><td className="py-1 pr-3">{extreme(row.shortest, true)}</td><td className="py-1">{extreme(row.longest, true)}</td></tr>)}</tbody></table></div>
      <div className="space-y-2"><h3 className="text-sm font-semibold">{t('dayphase.year.dates')}</h3>
        <div className="flex flex-wrap gap-2">
          {stichtage.map(([date, name]) => <Button key={date} aria-pressed={day === date} onClick={() => setDay(day === date ? '' : date)}>{t(`dayphase.year.${name}`)}</Button>)}
          {shown.clock_changes.map(date => <Button key={date} aria-pressed={day === date} onClick={() => setDay(day === date ? '' : date)}>{t('dayphase.year.dst')} {date.split('-').reverse().join('.')}</Button>)}
        </div>
        {day && dayPlan.data?.available && <div><h4 className="mb-1 text-sm font-medium">{t('dayphase.year.dayplan', { date: day.split('-').reverse().join('.') })}</h4>
          <ol className="list-none space-y-1 p-0 text-sm">{dayPlan.data.phases.map(row => <li key={row.index}>{phaseLabel(row.phase)} · {clockOf(row.start)}{dateOf(row.start) !== dayPlan.data!.date && ` ${t('dayphase.nextDay')}`} – {clockOf(row.end)} · {t('dayphase.minutes', { value: Math.round(row.minutes) })}</li>)}</ol></div>}
      </div>
      <Link to="/day-phase/edit" className="inline-flex min-h-9 items-center rounded-[var(--radius)] border border-line px-3 text-sm">{t('dayphase.year.toEdit')}</Link>
    </section>}
  </div>;
}

export default function DayPhasePage() {
  const path = useLocation().pathname;
  const phase = useDayPhase();
  const view = path.endsWith('/edit') ? 'edit' : path.endsWith('/year') ? 'year' : 'today';
  return <>
    <PageHeader title={t(view === 'edit' ? 'nav.editTimes' : view === 'year' ? 'nav.yearPreview' : 'nav.today')} description={t('nav.dayPhase')} />
    {phase.loading ? <Spinner /> : <>
      {!phase.id && <Notice tone="warn" className="mb-4">{t('dayphase.noContract')}</Notice>}
      {view === 'today' ? <Today id={phase.id} saved={phase.saved} /> : view === 'edit' ? <Edit id={phase.id} parameters={phase.parameters} savedNumbers={phase.saved} /> : <Year savedNumbers={phase.saved} />}
    </>}
  </>;
}
