import { answerName } from '@/features/ask/ask';
import { answerWord, notApplicableText } from '@/features/ask/shipped';
import { str, type FieldSchema } from '@/features/authoring/model';
import { sourceName } from '@/features/changes/words';
import { sentence } from '@/features/ask/words';
import { hasTranslation, t } from '@/i18n';
import type { FieldValue } from '@/lib/types';
import { clockOf, dayText, daysAgo, whenLabel } from '@/lib/when';
import { seriesPoints, useHistoryChanges, type Cause, type HistoryChanges } from '../historyChanges';
import { historyIntervals, usable, windowPoints } from '../historyModel';
import { coreFields, technicalValue } from '../outputPresentation';
import { contractFieldLabel, contractFieldValue } from '../presentation';
import type { Detail } from './useDetail';

/** One stretch of time with the same answer. */
export interface Stretch {
  start: number; end: number; text: string; value: unknown;
  /** Nothing was recorded; `reason` says why. */
  gap: boolean; reason?: string;
  /** Prisma answered, but could not name a value. */
  unclear: boolean;
  /** What brought the answer about; empty when nobody recorded it, missing until the server was asked. */
  causes?: Cause[];
  /** Still valid at the end of the window. */
  current: boolean;
  /** Began before the window. */
  cut: boolean;
}

const OPEN: Record<string, string> = { true: 'open', false: 'closed' };
export function valueText(typeId: string, name: string, field: FieldValue, schema?: FieldSchema, now?: number): string {
  if (typeId === 'opening_zone.facts' && ['any_open', 'any_tilted', 'all_closed'].includes(name)) return t(name === 'any_open' ? `ux.ask.opening.state.${OPEN[String(field.value)]}` : field.value ? 'ux.ask.yes' : 'ux.ask.no');
  if (typeId.startsWith('opening.') && name === 'value' && hasTranslation(`ux.ask.opening.state.${str(field.value)}`)) return t(`ux.ask.opening.state.${str(field.value)}`);
  if (typeof field.value === 'string' && (schema?.type === 'timestamp' || /^\d{4}-\d\d-\d\dT/.test(field.value)) && now !== undefined) return daysAgo(field.value, now) === 0 ? t('ux.contract.today', { time: clockOf(field.value) }) : sentence(whenLabel(field.value, now));
  const word = name === answerName(typeId, [name, 'value']) ? answerWord(typeId, field.value) : null;
  return word ?? sentence(contractFieldValue(typeId, name, field, schema));
}

const secondsText = (count: number) => count === 1 ? t('ux.history.second') : t('ux.history.seconds', { count });
const BRIEF = 60_000;
/** An answer Prisma gave without a value, in words that fit how long it lasted. */
function stateText(field: FieldValue, detail: Pick<Detail, 'fields' | 'asked'>, name: string, lasted: number): string {
  if (field.status === 'not_applicable') return notApplicableText(detail.asked.typeId, detail.fields[name]);
  if (field.status === 'unresolved') return t(lasted < 3_600_000 ? 'ux.history.unresolved' : 'ux.history.unresolvedLong');
  return field.status === 'unknown' ? t('ux.ask.unknown') : t('ux.history.empty');
}

export function stretches(history: HistoryChanges | null, detail: Pick<Detail, 'id' | 'fields' | 'asked' | 'now'>, name: string, since: number, until: number): Stretch[] {
  const points = windowPoints(seriesPoints(history, name), since, until);
  const result: Stretch[] = [];
  for (const part of historyIntervals(points, until)) {
    if (part.end <= part.start && part.closed) continue;
    const { field, causes, sampleAt, again } = part.point; const gap = !field; const known = usable(field);
    const text = gap ? t('ux.history.gap') : known ? valueText(detail.asked.typeId, name, field!, detail.fields[name], detail.now) : stateText(field!, detail, name, part.end - part.start);
    const before = result.at(-1);
    if (before && before.gap === gap && before.text === text) { before.end = part.end; before.current = !part.closed; continue; }
    // A planned phase starts on the full minute the day bar names.
    const start = detail.asked.typeId === 'day.phase' && !sampleAt ? Math.min(Math.round(part.start / 60_000) * 60_000, part.end) : part.start;
    result.push({ start, end: part.end, text, value: field?.value ?? null, gap, reason: gap ? part.point.reason : undefined, unclear: !gap && ['unknown', 'unresolved'].includes(field!.status), causes: again ? [] : causes, current: !part.closed, cut: !!sampleAt || part.start === since });
  }
  // Before the first record nothing is known; that is no gap in the recording.
  return result[0]?.gap && points[0]?.reason === 'no_recording' ? result.slice(1) : result;
}

/** Short stretches carry their length, so an hour and a blink never look alike. */
export const briefText = (part: Stretch): string | null => !part.current && part.end - part.start < BRIEF ? secondsText(Math.max(1, Math.round((part.end - part.start) / 1000))) : null;

export interface Entry { part: Stretch; /** The last real answer before it. */ before?: Stretch; kind: 'gap' | 'brief' | 'first' | 'change' }
/**
 * The stretches as the entries a person reads. An interruption and a moment without
 * an answer have a line of their own; the same answer after them is no change.
 */
export function entries(parts: Stretch[]): Entry[] {
  const result: Entry[] = []; let known: Stretch | undefined;
  for (const part of parts) {
    if (part.gap) { result.push({ part, kind: 'gap' }); continue; }
    if (part.unclear && briefText(part) && known) { result.push({ part, before: known, kind: 'brief' }); continue; }
    if (known?.text !== part.text) result.push(known ? { part, before: known, kind: 'change' } : { part, kind: 'first' });
    known = part;
  }
  return result;
}
/** How often the answer really changed. "Unknown" in between is no answer. */
export function changeCount(parts: Stretch[]): number {
  const answers = parts.filter(part => !part.gap && !part.unclear).map(part => part.text);
  return answers.filter((text, index) => index > 0 && text !== answers[index - 1]).length;
}

/** The history of a contract as every view of it reads it. */
export const useRecorded = useHistoryChanges;

export function seriesNames(detail: Detail): { core: string[]; more: string[] } {
  const names = Object.keys(detail.envelope?.fields ?? detail.fields).filter(name => detail.fields[name]?.technical !== true && !technicalValue(name, detail.envelope?.fields[name]));
  const core = detail.asked.typeId === 'opening_zone.facts' ? names.filter(name => name === answerName(detail.asked.typeId, names)) : coreFields(detail.asked.typeId, names);
  return { core, more: names.filter(name => !core.includes(name)) };
}
export function seriesTitle(detail: Detail, name: string): string {
  const { typeId } = detail.asked;
  if (typeId === 'opening_zone.facts' && name === 'any_open' || typeId.startsWith('opening.') && name === 'value') return detail.asked.name;
  if (['wake_next_wake_start', 'next_wake_start'].includes(name)) return t('ux.sleep.next');
  if (name === 'value') return ['sleep.state_view', 'sleep.flow'].includes(typeId) ? t('ux.contract.state') : detail.asked.name;
  return contractFieldLabel(typeId, name);
}

const quoted = (title: string | null, artist: string | null) => title && artist ? t('ux.history.cause.songBy', { title, artist }) : t('ux.history.cause.song', { title: title ?? artist ?? '' });
/** Why an answer came about, with a link when exactly one source did it. */
export function causeOf(part: Stretch, detail: Pick<Detail, 'config'>): { text: string; to?: string } | null {
  if (!part.causes?.length) return null;
  const words = part.causes.map(cause => cause.kind === 'song' ? quoted(cause.title, cause.artist)
    : cause.kind === 'source' ? sourceName(detail.config, cause.source_id)
      : cause.kind === 'silent' ? t('ux.history.cause.silent', { name: sourceName(detail.config, cause.source_id) })
        : t(`ux.history.cause.${cause.kind}`));
  const only = part.causes.length === 1 ? part.causes[0]! : null;
  return { text: [...new Set(words)].join(' · '), ...(only && 'source_id' in only ? { to: `/sources/devices?source_id=${encodeURIComponent(only.source_id)}` } : {}) };
}
/** Why nothing was recorded, in everyday words. */
export const gapText = (part: Stretch): string => t(hasTranslation(`ux.history.gapReason.${part.reason}`) ? `ux.history.gapReason.${part.reason}` : 'ux.history.gapReason.other');
/** "08:02 Uhr" today, otherwise with the day. */
export const momentLabel = (at: number, now: number) => whenLabel(at, now);
/** "Von gestern 10:31 Uhr bis jetzt" */
export const windowText = (since: number, now: number) => { const days = daysAgo(since, now); return t(`ux.history.window.${days === 0 ? 'today' : days === 1 ? 'yesterday' : 'date'}`, { time: clockOf(since), day: dayText(since) }); };
