import { ChevronLeft, ChevronRight, CircleHelp, House, Moon, Sunrise, Sunset, type LucideIcon } from 'lucide-react';
import { useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { Link } from 'react-router';
import { t } from '@/i18n';
import { cn } from '@/lib/utils';
import { hourTicks, placeLabels, placeOn, sunMarks } from './barModel';
import { clockOf, type Plan, type PlanPhase } from './model';
import { phaseName } from './names';
import { personText, type DayPerson, type PersonState } from './people';

/**
 * The day bar (UX §7.2a). It only draws what it is given: no request, no
 * contract and no page around it. Prisma, Somnus and Kaleido can place it
 * anywhere and put further lines below it.
 */
const MAIN_PHASES = Object.keys({ morning: 0, day: 0, evening: 0, night: 0 });
const colour = (main: string): CSSProperties => ({ '--phase': `var(--phase-${main})` }) as CSSProperties;
const percent = (share: number) => `${(share * 100).toFixed(3)}%`;
const SUN_LABEL = 58;

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const node = ref.current;
    if (!node) return;
    const measure = () => setWidth(node.clientWidth);
    measure();
    if (typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return { ref, width: width || 600 };
}

const STATE_ICON: Partial<Record<PersonState, LucideIcon>> = { asleep: Moon, away: House, unknown: CircleHelp };
export const OUTLINE = ['var(--primary)', 'var(--success)', 'var(--phase-morning)'];

/** The first letter of the name, "D" for the one nameless person. */
export const initialOf = (person: DayPerson) => [...(person.name.trim() || t('ux.looks.you'))][0]!.toLocaleUpperCase('de');
/** A person: picture or first letter and the outline colour tell people apart, outline style and symbol tell the state. */
export function PersonFigure({ person }: { person: DayPerson }) {
  const State = STATE_ICON[person.state];
  return <span role="img" aria-label={personText(person)} title={personText(person)} data-state={person.state} className="ux-person" style={{ '--person': OUTLINE[person.colour % OUTLINE.length] } as CSSProperties}>
    {person.image ? <img src={person.image} alt="" className="ux-person-image" /> : <span className="ux-person-initial" aria-hidden="true">{initialOf(person)}</span>}
    {State && <span className="ux-person-state"><State size={14} strokeWidth={2} aria-hidden="true" /></span>}
  </span>;
}

export interface DayBarProps {
  plan: Plan;
  /** The moment of the now line; leave it out for any other day. */
  now?: number;
  /** The running phase, from the contract. */
  live?: number;
  people?: DayPerson[];
  /** Where the figures lead; without it they are only shown. */
  peopleTo?: string;
  selected?: number;
  onSelect?: (index: number) => void;
}

export function DayBar({ plan, now, live, people = [], peopleTo, selected, onSelect }: DayBarProps) {
  const { ref, width } = useWidth<HTMLDivElement>();
  const at = now === undefined ? null : placeOn(plan, now);
  const line = at === null ? null : at * width;
  const suns = sunMarks(plan);
  const labels = placeLabels(suns.map(sun => sun.at * width), line, width, SUN_LABEL);
  const crowd = at === null ? [] : people;
  const perRow = Math.max(1, Math.floor(width / 46));
  const crowdWidth = Math.min(crowd.length, perRow) * 46;
  const crowdStart = line === null ? 0 : Math.max(-4, Math.min(width - crowdWidth + 4, line - crowdWidth / 2));
  const figures = crowd.map(person => <PersonFigure key={person.id} person={person} />);
  const clock = now === undefined ? '' : new Intl.DateTimeFormat('de-DE', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Berlin' }).format(now);
  const name = (row: PlanPhase) => t('ux.day.segment', { phase: phaseName(row.phase), start: clockOf(row.start), end: clockOf(row.end) });
  return <div ref={ref} className="ux-daybar">
    {line !== null && <div className="ux-now">
      <time className="ux-now-time" style={{ left: Math.max(18, Math.min(width - 18, line)) }}>{clock}</time>
      {crowd.length > 0 && <div style={{ marginLeft: crowdStart, width: crowdWidth }}>{peopleTo ? <Link to={peopleTo} className="ux-crowd">{figures}</Link> : <div className="ux-crowd">{figures}</div>}</div>}
    </div>}
    <div className="ux-suns">
      {line !== null && <span className="ux-now-line" style={{ left: line }} />}
      {suns.map((sun, index) => {
        const anchor = sun.at * width; const label = labels[index]!; const Icon = sun.kind === 'sunrise' ? Sunrise : Sunset;
        const from = Math.min(anchor, label.start); const to = Math.max(anchor, label.end);
        return <div key={sun.kind} className="ux-sun" style={{ left: from, width: to - from }}>
          <span className="ux-sun-tick" style={{ left: anchor - from }} />
          <span className={cn('ux-sun-label', sun.kind === 'sunrise' && 'text-warn')} style={{ left: label.start - from, width: SUN_LABEL }} role="img" aria-label={t(`ux.day.${sun.kind}`, { time: sun.time })}><Icon size={17} strokeWidth={1.75} aria-hidden="true" /><span className="text-fg">{sun.time}</span></span>
        </div>;
      })}
    </div>
    <div className="ux-track" role={onSelect ? 'group' : 'img'} aria-label={t('ux.day.segments')}>
      {plan.phases.map(row => {
        const style = { flex: `${Math.max(1, row.minutes)} 0 0`, ...colour(row.main) };
        const state = { className: 'ux-part', 'data-live': row.index === live || undefined, style };
        return onSelect
          ? <button key={row.index} type="button" {...state} aria-label={name(row)} aria-pressed={row.index === selected} onClick={() => onSelect(row.index)} />
          : <span key={row.index} {...state} data-chosen={row.index === selected || undefined} />;
      })}
    </div>
    <div className="ux-ticks" aria-hidden="true">
      <span style={{ left: 0 }}>{clockOf(plan.phases[0]!.start)}</span>
      {hourTicks(plan).map(tick => <span key={tick.key} className={cn('ux-tick-middle', tick.extra && 'max-sm:hidden')} style={{ left: percent(tick.at) }}>{tick.label}</span>)}
      <span style={{ right: 0 }}>{clockOf(plan.phases.at(-1)!.end)}</span>
    </div>
  </div>;
}

/** The same day as one thin line, for lists and small cards. */
export function MiniDayBar({ plan, now, live, thin = false, offset, className }: { plan: Plan; now?: number; live?: number; thin?: boolean; offset?: string; className?: string }) {
  const at = now === undefined ? null : placeOn(plan, now);
  return <div aria-hidden="true" className={cn('ux-mini', thin && 'ux-mini-thin', className)} style={{ marginLeft: offset }}>
    {plan.phases.map(row => <i key={row.index} data-live={row.index === live || undefined} style={{ flex: `${Math.max(1, row.minutes)} 0 0`, ...colour(row.main) }} />)}
    {at !== null && <span style={{ left: percent(at) }} />}
  </div>;
}

export function DayLegend() {
  return <ul className="ux-legend">{MAIN_PHASES.map(main => <li key={main} style={colour(main)}>{t(`dayphase.main.${main}`)}</li>)}</ul>;
}

/** Arrows reach even the shortest phase on a phone; the text always names phase and time. */
export function PhasePicker({ plan, selected, live, onSelect }: { plan: Plan; selected: number; live?: number; onSelect: (index: number) => void }) {
  const row = plan.phases[selected] ?? plan.phases[0]!;
  const phase = phaseName(row.phase);
  const step = (by: number) => onSelect((selected + by + plan.phases.length) % plan.phases.length);
  return <div className="ux-pick">
    <button type="button" className="ux-icon-button" aria-label={t('ux.day.previous')} onClick={() => step(-1)}><ChevronLeft size={18} aria-hidden="true" /></button>
    <div aria-live="polite" className="min-w-0"><b className="block font-semibold">{selected === live ? t('ux.day.nowPrefix', { phase }) : phase}</b><span className="ux-small">{t('ux.day.range', { start: clockOf(row.start), end: clockOf(row.end) })}</span></div>
    <button type="button" className="ux-icon-button" aria-label={t('ux.day.next')} onClick={() => step(1)}><ChevronRight size={18} aria-hidden="true" /></button>
  </div>;
}

/** Further lines below the bar, for example sleep times. */
export const DayLines = ({ children }: { children: ReactNode }) => <div className="ux-daylines">{children}</div>;
