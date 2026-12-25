import { t } from '@/i18n';

/** Points in time as a person says them, always in local (Berlin) time. */
const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Berlin', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
const dayAndMonth = new Intl.DateTimeFormat('de-DE', { timeZone: 'Europe/Berlin', day: 'numeric', month: 'long' });

type Moment = string | number;
const at = (value: Moment) => typeof value === 'number' ? value : Date.parse(value);
/** "18. Dezember" */
export const dayText = (value: Moment): string => dayAndMonth.format(at(value));
export const localDay = (value: Moment): string => parts.format(at(value)).slice(0, 10);
export const clockOf = (value: Moment): string => parts.format(at(value)).slice(-5);
/** Midnight in local (Berlin) time, also on days when the clocks change. */
export function midnight(now: number): number {
  const day = localDay(now); const guess = Date.parse(`${day}T00:00:00Z`);
  return [guess - 7_200_000, guess - 3_600_000].find(at => localDay(at) === day && clockOf(at) === '00:00') ?? guess - 3_600_000;
}
/** A planned moment on the full minute, as the day bar names it; measured moments keep their seconds. */
export const wholeMinute = (value: string): string => { const moment = Date.parse(value); return Number.isFinite(moment) ? new Date(Math.round(moment / 60_000) * 60_000).toISOString() : value; };
/** Whole local days between a moment and now; 0 is today, 1 yesterday, -1 tomorrow. */
export const daysAgo = (value: Moment, now: number): number => Math.round((Date.parse(localDay(now)) - Date.parse(localDay(value))) / 86_400_000);

/** "um 08:02 Uhr", "gestern um 21:10 Uhr", "morgen um 07:00 Uhr", "am 18. Dezember um 21:10 Uhr" */
export function whenText(value: Moment, now: number): string {
  if (!Number.isFinite(at(value))) return t('alpha7.time.unknown');
  const distance = daysAgo(value, now);
  const key = distance === 0 ? 'today' : distance === 1 ? 'yesterday' : distance === -1 ? 'tomorrow' : 'date';
  return t(`ux.when.${key}`, { time: clockOf(value), day: dayAndMonth.format(at(value)) });
}
/** After "seit": "heute um 08:02 Uhr", "dem 18. Dezember um 21:10 Uhr" */
export function sinceText(value: Moment, now: number): string {
  if (!Number.isFinite(at(value))) return t('alpha7.time.unknown');
  const distance = daysAgo(value, now);
  return t(`ux.since.${distance === 0 ? 'today' : distance === 1 ? 'yesterday' : 'date'}`, { time: clockOf(value), day: dayAndMonth.format(at(value)) });
}
/** A whole sentence: "Seit 08:02 Uhr.", "Seit gestern um 21:10 Uhr." */
export const sinceSentence = (value: Moment, now: number): string => daysAgo(value, now) === 0 ? t('ux.answer.sinceToday', { time: clockOf(value) }) : t('ux.answer.since', { since: sinceText(value, now) });
/** The same moment as a short label in front of an entry: "08:02 Uhr", "Gestern · 21:10 Uhr". */
export function whenLabel(value: Moment, now: number): string {
  if (!Number.isFinite(at(value))) return t('alpha7.time.unknown');
  const distance = daysAgo(value, now);
  const key = distance === 0 ? 'today' : distance === 1 ? 'yesterday' : distance === -1 ? 'tomorrow' : 'date';
  return t(`ux.whenLabel.${key}`, { time: clockOf(value), day: dayAndMonth.format(at(value)) });
}
/** "21 Minuten", "2 Stunden und 5 Minuten", "3 Tage" */
export function spanOf(milliseconds: number): string {
  const minutes = Math.max(0, Math.floor(milliseconds / 60_000));
  const count = (key: string, value: number) => t(value === 1 ? `ux.span.${key}` : `ux.span.${key}s`, { count: value });
  if (minutes < 60) return count('minute', minutes);
  if (minutes < 1440) return minutes % 60 ? t('ux.time.and', { first: count('hour', Math.floor(minutes / 60)), second: count('minute', minutes % 60) }) : count('hour', minutes / 60);
  return count('day', Math.floor(minutes / 1440));
}
