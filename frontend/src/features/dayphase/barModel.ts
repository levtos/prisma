import { hasTranslation, t } from '@/i18n';
import { clockOf, type Plan, type PlanPhase } from './model';
import { phaseName } from './names';

/** Geometry and wording of the day bar. Pure functions, no React. */
const DAY = 86_400_000;
export const barStart = (plan: Plan) => Date.parse(plan.phases[0]!.start);
export const barEnd = (plan: Plan) => Date.parse(plan.phases.at(-1)!.end);
/** Position on the bar from 0 to 1, or null when the moment is outside this operating day. */
export function placeOn(plan: Plan, at: number): number | null {
  const start = barStart(plan); const end = barEnd(plan);
  return Number.isFinite(at) && at >= start && at <= end && end > start ? (at - start) / (end - start) : null;
}

/** The phase that runs at a moment. */
export const phaseAt = (plan: Plan, at: number): PlanPhase | undefined => plan.phases.find(row => at >= Date.parse(row.start) && at < Date.parse(row.end));

const offsetOf = (iso: string) => /(Z|[+-]\d{2}:\d{2})$/.exec(iso)?.[1] ?? 'Z';
export function dayAfter(date: string, days = 1): string {
  return new Date(Date.parse(`${date}T12:00:00Z`) + days * DAY).toISOString().slice(0, 10);
}

export interface Tick { key: string; label: string; at: number; extra: boolean }
/** Whole hours between the first and the last phase: noon always, 18:00 and midnight where there is room. */
export function hourTicks(plan: Plan): Tick[] {
  const rows = [
    { key: 'noon', time: `${plan.date}T12:00:00${offsetOf(plan.sunrise || plan.phases[0]!.start)}`, hour: 12, extra: false },
    { key: 'evening', time: `${plan.date}T18:00:00${offsetOf(plan.sunset || plan.phases.at(-1)!.end)}`, hour: 18, extra: true },
    { key: 'midnight', time: `${dayAfter(plan.date)}T00:00:00${offsetOf(plan.sunset || plan.phases.at(-1)!.end)}`, hour: 0, extra: true },
  ];
  return rows.flatMap(row => { const at = placeOn(plan, Date.parse(row.time)); return at === null || at < 0.08 || at > 0.92 ? [] : [{ key: row.key, label: t('ux.time.hour', { value: row.hour }), at, extra: row.extra }]; });
}

export interface SunMark { kind: 'sunrise' | 'sunset'; time: string; at: number }
/** Sunrise and sunset; a missing value has no symbol and nothing is estimated. */
export function sunMarks(plan: Plan): SunMark[] {
  return (['sunrise', 'sunset'] as const).flatMap(kind => {
    const iso = plan[kind];
    const at = typeof iso === 'string' ? placeOn(plan, Date.parse(iso)) : null;
    return at === null ? [] : [{ kind, time: clockOf(iso), at }];
  });
}

export interface PlacedLabel { start: number; end: number }
/**
 * Places the sun times in their lane. A label normally stands right of its tick.
 * It moves on when the now line or its neighbour is in the way, and stands left
 * of the tick when the bar ends. All values are pixels.
 */
export function placeLabels(anchors: number[], now: number | null, width: number, label: number, gap = 6): PlacedLabel[] {
  const placed: PlacedLabel[] = [];
  const free = (start: number) => {
    const end = start + label;
    return start >= 0 && end <= width && (now === null || end + gap <= now + 0.01 || start - gap >= now - 0.01) && placed.every(other => end + gap <= other.start || start >= other.end + gap);
  };
  for (const anchor of anchors) {
    const right = [anchor + gap, ...(now === null ? [] : [now + gap]), ...placed.map(other => other.end + gap)].filter(start => start >= anchor + gap - 0.01).sort((a, b) => a - b);
    const left = [anchor - gap - label, ...(now === null ? [] : [now - gap - label]), ...placed.map(other => other.start - gap - label)].filter(start => start <= anchor - gap - label + 0.01).sort((a, b) => b - a);
    const start = [...right, ...left].find(free) ?? Math.max(0, Math.min(width - label, anchor + gap));
    placed.push({ start, end: start + label });
  }
  return placed;
}

/** "10 Minuten", "2 Stunden und 5 Minuten". */
export function spanText(milliseconds: number): string {
  const total = Math.max(0, Math.round(milliseconds / 60_000));
  const hours = Math.floor(total / 60); const minutes = total % 60;
  const hourText = hours ? t(hours === 1 ? 'ux.time.oneHour' : 'ux.time.hours', { count: hours }) : '';
  const minuteText = minutes || !hours ? t(minutes === 1 ? 'ux.time.oneMinute' : 'ux.time.minutes', { count: minutes }) : '';
  return hourText && minuteText ? t('ux.time.and', { first: hourText, second: minuteText }) : hourText || minuteText;
}

/** "In 10 Minuten beginnt der Vormittag." */
export function nextPhaseText(next: string, milliseconds: number): string {
  const begins = hasTranslation(`ux.phase.begins.${next}`) ? t(`ux.phase.begins.${next}`) : t('ux.phase.beginsOwn', { phase: phaseName(next) });
  return milliseconds < 60_000 ? t('ux.phase.nextSoon', { begins }) : t('ux.phase.nextIn', { span: spanText(milliseconds), begins });
}
