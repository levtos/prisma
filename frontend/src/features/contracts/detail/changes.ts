import { useMemo } from 'react';
import { useQueries } from '@tanstack/react-query';
import { answerName } from '@/features/ask/ask';
import { answerWord } from '@/features/ask/shipped';
import { asArray, str, type FieldSchema } from '@/features/authoring/model';
import { sentence } from '@/features/ask/words';
import { hasTranslation, t } from '@/i18n';
import { api } from '@/lib/api';
import { isObject, type JsonObject } from '@/lib/json';
import type { Envelope, FieldValue, HistoryItem } from '@/lib/types';
import { clockOf, sinceText, daysAgo, whenLabel } from '@/lib/when';
import { historyIntervals, historyPoints, mergePublications, publication, usable, windowPoints } from '../historyModel';
import { useWindowHistory } from '../historyWindow';
import { coreFields, technicalValue } from '../outputPresentation';
import { contractFieldLabel, contractFieldValue } from '../presentation';
import type { Detail } from './useDetail';

/** One stretch of time with the same answer; `gap` when nothing usable was recorded. */
export interface Stretch { start: number; end: number; text: string; value: unknown; gap: boolean; evidence: string[]; /** Still valid at the end of the window. */ current: boolean; /** Began before the window. */ cut: boolean }

const OPEN: Record<string, string> = { true: 'open', false: 'closed' };
export function valueText(typeId: string, name: string, field: FieldValue, schema?: FieldSchema, now?: number): string {
  if (typeId === 'opening_zone.facts' && ['any_open', 'any_tilted', 'all_closed'].includes(name)) return t(name === 'any_open' ? `ux.ask.opening.state.${OPEN[String(field.value)]}` : field.value ? 'ux.ask.yes' : 'ux.ask.no');
  if (typeId.startsWith('opening.') && name === 'value' && hasTranslation(`ux.ask.opening.state.${str(field.value)}`)) return t(`ux.ask.opening.state.${str(field.value)}`);
  if (typeof field.value === 'string' && (schema?.type === 'timestamp' || /^\d{4}-\d\d-\d\dT/.test(field.value)) && now !== undefined) return daysAgo(field.value, now) === 0 ? t('ux.contract.today', { time: clockOf(field.value) }) : sentence(whenLabel(field.value, now));
  const word = name === answerName(typeId, [name, 'value']) ? answerWord(typeId, field.value) : null;
  return word ?? sentence(contractFieldValue(typeId, name, field, schema));
}

export function stretches(rows: HistoryItem[], gaps: HistoryItem[], detail: Pick<Detail, 'id' | 'fields' | 'asked' | 'now'>, name: string, since: number, until: number): Stretch[] {
  const points = windowPoints(historyPoints(rows, detail.id, name, undefined, gaps), since, until);
  const result: Stretch[] = [];
  for (const part of historyIntervals(points, until)) {
    if (part.end <= part.start && part.closed) continue;
    // A published "unknown" is an answer of its own; a gap is only where nothing was published.
    const unknown = part.point.field?.status === 'unknown'; const gap = !unknown && !usable(part.point.field); const text = unknown ? t('ux.ask.unknown') : gap ? t('ux.history.gap') : valueText(detail.asked.typeId, name, part.point.field!, detail.fields[name], detail.now);
    const before = result.at(-1);
    if (before && before.gap === gap && before.text === text) { before.end = part.end; before.current = !part.closed; continue; }
    // A planned phase starts on the full minute the day bar names.
    const start = detail.asked.typeId === 'day.phase' && !part.point.sampleAt ? Math.min(Math.round(part.start / 60_000) * 60_000, part.end) : part.start;
    result.push({ start, end: part.end, text, value: part.point.field?.value ?? null, gap, evidence: part.point.field?.evidence ?? [], current: !part.closed, cut: !!part.point.sampleAt || part.start === since });
  }
  // Before the first record nothing is known; that is no gap in the recording.
  return result[0]?.gap && points[0]?.reason === 'no_recording' ? result.slice(1) : result;
}

/** Published answers of a time window plus the answer on screen right now. */
export function useRecorded(id: string, envelope: Envelope | null, since: number, until: number, enabled = true) {
  const history = useWindowHistory('contracts', id, since, until, enabled); const gaps = useWindowHistory('gaps', undefined, since, until, enabled);
  const rows = useMemo(() => mergePublications(history.data ?? [], envelope ? [publication(envelope)] : []), [history.data, envelope]);
  return { rows, gaps: gaps.data ?? [], pending: enabled && (history.isPending || gaps.isPending), failed: history.isError || gaps.isError, retry: () => { void history.refetch(); void gaps.refetch(); } };
}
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

/** Which source a recorded answer names as its proof. Only a single proof is a cause; everything else stays "not recorded". */
export function useCauses(changes: Stretch[], detail: Detail): Map<string, { name: string; to: string }> {
  const references = [...new Set(changes.filter(change => change.evidence.length === 1).map(change => change.evidence[0]!))].slice(0, 40);
  const rows = useQueries({ queries: references.map(reference => ({ queryKey: ['evidence-reference', reference], queryFn: () => api<JsonObject>(`evidence/reference/${encodeURIComponent(reference)}`), retry: false, staleTime: Infinity })) });
  const sources = asArray(detail.config.sources).filter(isObject); const result = new Map<string, { name: string; to: string }>();
  references.forEach((reference, index) => { const id = str(rows[index]?.data?.source_id); const source = sources.find(row => row.source_id === id); if (source) result.set(reference, { name: str(source.display_name) || id, to: `/sources/devices?source_id=${encodeURIComponent(id)}` }); });
  return result;
}
export const causeOf = (change: Stretch, causes: Map<string, { name: string; to: string }>, detail: Detail) =>
  causes.get(change.evidence.length === 1 ? change.evidence[0]! : '') ?? (change.current && detail.reporter && detail.asked.since && Math.abs(Date.parse(detail.asked.since) - change.start) < 60_000 ? { name: detail.reporter.name, to: detail.reporter.href } : undefined);
/** "08:02 Uhr" today, otherwise with the day. */
export const momentLabel = (at: number, now: number) => whenLabel(at, now);
export const windowStart = (since: number, now: number) => t('ux.history.since', { when: sinceText(since, now) });
