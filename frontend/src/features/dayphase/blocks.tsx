import { Calendar, CircleHelp, Clock, ListFilter, Sun, Sunrise, Sunset } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Link, useSearchParams } from 'react-router';
import { Actions, ButtonLink, Card, Hero, Pill, Row, Rows, Section, TextButton, TextLink } from '@/components/ui/blocks';
import { Dialog } from '@/components/ui/dialog';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { clockOf as localClock, wholeMinute } from '@/lib/when';
import { nextPhaseText, dayAfter } from './barModel';
import { dayAndYear } from './dates';
import { DayBar, DayLegend, DayLines, MiniDayBar, PhasePicker } from './DayBar';
import { clockOf, dateOf, type Plan } from './model';
import { phaseName } from './names';
import { useDayContract, useDayPlan, useToday, type Today } from './useDay';

/** A phase begins at the full minute the day bar names, never a minute earlier. */
const clock = (iso: string) => localClock(wholeMinute(iso));

/** What is known about the running phase, in words. */
function phaseWords({ plan, index, phase, start, end, now }: Today) {
  if (!phase) return null;
  const row = index === undefined ? undefined : plan?.phases[index];
  const until = end ?? row?.end; const since = start ?? row?.start;
  const next = index === undefined ? undefined : plan?.phases[(index + 1) % plan.phases.length];
  return { name: phaseName(phase), next: next && until ? nextPhaseText(next.phase, Date.parse(until) - now) : '', range: since && until ? t('ux.day.since', { start: clock(since), end: clock(until) }) : '' };
}

/** No bar is guessed while the phase is unknown; one sentence says why and what helps. */
export function UnknownPhase({ today }: { today: Today }) {
  const [text, to, action] = !today.contract.id
    ? ['dayphase.noContract', '/contracts/list/all?new=1', 'ux.day.unknown.create'] as const
    : today.siteMissing ? ['dayphase.noSite', '/settings/installation', 'ux.day.unknown.setup'] as const
      : today.live.stale ? ['ux.day.unknown.stale', '/settings/system', 'ux.day.unknown.status'] as const
        : [today.contract.own ? 'ux.day.unknown.own' : 'ux.day.unknown.sun', `/contracts/view/${encodeURIComponent(today.contract.id)}`, 'ux.day.unknown.check'] as const;
  return <Card><Hero sub={t(text)}>{t('dayphase.unknown')}</Hero><Actions><ButtonLink primary to={to}>{t(action)}</ButtonLink></Actions></Card>;
}

/**
 * "Tagesphase · Heute": heading, bar, picker and links in one card. Further
 * lines (for example sleep times in Somnus) go in as children.
 */
export function DayCard({ children }: { children?: ReactNode }) {
  const today = useToday();
  const [params, setParams] = useSearchParams();
  const [why, setWhy] = useState(false);
  if (today.loading) return <Card><Spinner /></Card>;
  if (today.error) return <Notice tone="bad">{describeError(today.error)}</Notice>;
  const words = phaseWords(today);
  const { plan, index } = today;
  if (!words || !plan) return <UnknownPhase today={today} />;
  const asked = params.get('phase');
  const chosen = asked !== null && /^\d+$/.test(asked) && Number(asked) < plan.phases.length ? Number(asked) : index;
  const select = (next: number | undefined) => setParams(previous => { const result = new URLSearchParams(previous); if (next === undefined || next === index) result.delete('phase'); else result.set('phase', String(next)); return result; }, { replace: true });
  return <Card>
    <div className="flex items-center justify-between gap-3"><h2 className="flex items-center gap-2.5 font-semibold"><Clock size={18} strokeWidth={1.75} aria-hidden="true" />{t('ux.day.card')}</h2><span className="ux-small ux-wide">{dayAndYear(plan.date)}</span></div>
    <Hero sub={<>{words.next && <span className="block text-accent">{words.next}</span>}<span className="ux-small">{words.range}</span></>}>{words.name}</Hero>
    {today.contract.all.length > 1 && <Actions>{today.contract.all.map(row => <Pill key={row.id} pressed={row.id === today.contract.id} onClick={() => setParams(row.id === today.contract.all[0]!.id ? {} : { contract: row.id }, { replace: true })}>{row.name || t('ux.day.own.name')}</Pill>)}</Actions>}
    <DayBar plan={plan} now={today.now} live={index} people={today.people} peopleTo="/day-phase/people" selected={chosen} onSelect={select} />
    <DayLegend />
    <PhasePicker plan={plan} selected={chosen ?? 0} live={index} onSelect={select} />
    <div className="flex flex-wrap items-center justify-between gap-x-3">
      <TextLink to={withContract('/day-phase/phases', today)}>{t(today.contract.own ? 'ux.day.own.all' : 'ux.day.all')}</TextLink>
      <TextButton onClick={() => select(undefined)}>{t('ux.day.now')}</TextButton>
      <TextButton icon={CircleHelp} onClick={() => setWhy(true)}>{t('dayphase.why')}</TextButton>
    </div>
    {children && <DayLines>{children}</DayLines>}
    {today.contract.own ? <OwnWhyDialog open={why} onOpenChange={setWhy} id={today.contract.id} /> : <WhyDialog open={why} onOpenChange={setWhy} date={plan.date} />}
  </Card>;
}

/** The chosen contract stays chosen on the pages below. */
export const withContract = (path: string, today: Today) => today.contract.id && today.contract.id !== today.contract.all[0]?.id ? `${path}?contract=${encodeURIComponent(today.contract.id)}` : path;

/** The times come from a rule somebody built: it explains itself on its own page. */
function OwnWhyDialog({ open, onOpenChange, id }: { open: boolean; onOpenChange: (open: boolean) => void; id: string }) {
  return <Dialog open={open} onOpenChange={onOpenChange} title={t('ux.day.why.title')} footer={<ButtonLink primary to={`/contracts/view/${encodeURIComponent(id)}`}>{t('ux.day.own.open')}</ButtonLink>}><p>{t('ux.day.own.why')}</p></Dialog>;
}

/** The small version for other pages: the phase, the next change and one thin line. */
export function DayMiniCard() {
  const today = useToday();
  if (today.loading) return <Card><Spinner /></Card>;
  const words = phaseWords(today);
  if (today.error || !words) return <UnknownPhase today={today} />;
  return <Link to="/day-phase" className="ux-card ux-pad block hover:border-accent">
    <Hero sub={words.next && <span className="text-accent">{words.next}</span>}>{words.name}</Hero>
    {today.plan && <><MiniDayBar plan={today.plan} now={today.now} live={today.index} /><DayLegend /></>}
  </Link>;
}

/** Yesterday, today and tomorrow, plus the reason in plain words. */
export function WhyDialog({ open, onOpenChange, date }: { open: boolean; onOpenChange: (open: boolean) => void; date: string }) {
  const { saved } = useDayContract();
  const days = [useDayPlan(dayAfter(date, -1), saved, { enabled: open }), useDayPlan(date, saved, { enabled: open }), useDayPlan(dayAfter(date), saved, { enabled: open })];
  return <Dialog open={open} onOpenChange={onOpenChange} title={t('ux.day.why.title')} footer={<ButtonLink primary to="/day-phase/year">{t('ux.day.why.year')}</ButtonLink>}>
    <div className="space-y-3.5">
      <p>{t('ux.day.why.forms')}</p>
      <Rows>{days.map((day, index) => <Row key={index} title={t(`ux.day.why.${['yesterday', 'today', 'tomorrow'][index]}`)} sub={day.isPending ? t('ux.loading') : day.data?.available ? t('ux.day.why.sun', { rise: clockOf(day.data.sunrise), set: clockOf(day.data.sunset) }) : t('dayphase.unknown')} />)}</Rows>
      <p>{t('ux.day.why.declination')}</p>
    </div>
  </Dialog>;
}

const SAME = 90_000;
/** Which phase change is tied to sunrise today; without an exact match, the phase around it. */
function sunSentence(plan: Plan, own: boolean): string {
  if (own) return t('ux.day.own.sentence');
  const rise = Date.parse(plan.sunrise);
  const index = plan.phases.findIndex(row => Math.abs(Date.parse(row.start) - rise) < SAME);
  if (index === 0) return t('ux.day.sun.starts', { phase: phaseName(plan.phases[0]!.phase) });
  if (index > 0) return t('ux.day.sun.ends', { phase: phaseName(plan.phases[index - 1]!.phase) });
  return t('ux.day.sun.moves');
}
export function SunBlock() {
  const { plan, phase, contract } = useToday();
  if (!plan || !phase) return null;
  return <Section title={t('ux.day.sun.title')}><Rows>
    {plan.sunrise && <Row icon={Sunrise} title={t('ux.day.sun.rise')} value={t('ux.time.clock', { time: clockOf(plan.sunrise) })} />}
    {plan.sunset && <Row icon={Sunset} title={t('ux.day.sun.set')} value={t('ux.time.clock', { time: clockOf(plan.sunset) })} />}
    <Row title={sunSentence(plan, contract.own)} />
  </Rows></Section>;
}

export function DayActions() {
  const { contract } = useToday();
  if (contract.own) return <Section title={t('ux.day.do.title')}><Rows>
    <Row icon={ListFilter} to={`/contracts/view/${encodeURIComponent(contract.id)}`} title={t('dayphase.change')} sub={t('ux.day.own.edit')} />
  </Rows></Section>;
  return <Section title={t('ux.day.do.title')}><Rows>
    <Row icon={Calendar} to="/day-phase/date" title={t('ux.day.do.date')} sub={t('ux.day.do.dateHint')} />
    <Row icon={Sun} to="/day-phase/year" title={t('ux.day.do.year')} sub={t('ux.day.do.yearHint')} />
    <Row icon={ListFilter} to="/day-phase/edit" title={t('dayphase.change')} sub={t('ux.day.do.editHint')} />
  </Rows></Section>;
}

/** Twelve lines with start and end. A repeated clock time names the first and the second one. */
export function PhaseRows({ plan, selected, link }: { plan: Plan; selected?: number; link?: boolean }) {
  const starts = plan.phases.map(row => clockOf(row.start));
  const moment = (iso: string, nth = 0) => t('ux.time.clock', { time: clockOf(iso) }) + (nth ? t('dayphase.nth', { label: t(nth === 1 ? 'dayphase.first' : 'dayphase.second') }) : '') + (dateOf(iso) !== plan.date ? ` ${t('dayphase.nextDay')}` : '');
  return <Rows>{plan.phases.map((row, index) => {
    const same = starts.filter(time => time === starts[index]).length > 1 ? starts.slice(0, index + 1).filter(time => time === starts[index]).length : 0;
    return <Row key={row.index} title={phaseName(row.phase)} sub={t('ux.day.fromTo', { start: moment(row.start, same), end: moment(row.end) })} to={link ? `/day-phase?phase=${row.index}` : undefined} selected={row.index === selected} value={row.index === selected ? t('dayphase.bar.current') : undefined} />;
  })}</Rows>;
}
