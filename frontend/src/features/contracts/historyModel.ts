import type { FieldValue } from '@/lib/types';
import type { Cause } from './historyChanges';

export interface HistoryPoint { at: string; field: FieldValue | null; sampleAt?: string; reason?: string; /** What the change came from; missing when nobody recorded it. */ causes?: Cause[]; /** The same answer after an interruption. */ again?: boolean }
export interface HistoryInterval { start: number; end: number; point: HistoryPoint; closed: boolean }
export const usable = (field: FieldValue | null) => !!field && ['valid', 'held'].includes(field.status) && field.value !== null;

export function windowPoints(points: HistoryPoint[], since?: number, until?: number): HistoryPoint[] {
  const sorted = points.filter(point => Number.isFinite(Date.parse(point.at))).slice().sort((a, b) => Date.parse(a.at) - Date.parse(b.at));
  if (since === undefined || until === undefined) return sorted;
  const boundary = sorted.filter(point => Date.parse(point.at) < since).at(-1);
  const visible = sorted.filter(point => Date.parse(point.at) >= since && Date.parse(point.at) <= until);
  const first = boundary ? { ...boundary, sampleAt: boundary.sampleAt ?? boundary.at, at: new Date(since).toISOString() } : { at: new Date(since).toISOString(), field: null, reason: 'no_recording' };
  return visible[0]?.at && Date.parse(visible[0].at) === since ? visible : [first, ...visible];
}

export function historyIntervals(points: HistoryPoint[], until: number): HistoryInterval[] {
  const result: HistoryInterval[] = [];
  const signature = (point: HistoryPoint) => JSON.stringify([point.field?.status, point.field?.value, point.reason, point.field?.reasons]);
  points.forEach((point, index) => {
    const start = Date.parse(point.at); const next = Date.parse(points[index + 1]?.at ?? ''); const end = Number.isFinite(next) ? next : until;
    if (end < start) return;
    const previous = result.at(-1);
    if (previous && previous.end === start && signature(previous.point) === signature(point)) { previous.end = end; previous.closed = index < points.length - 1; }
    else result.push({ start, end, point, closed: index < points.length - 1 });
  });
  return result;
}

/** Equidistant times prefer the earlier instant; at the same instant the latest
 * server publication wins. No small SVG dot has to be hit. */
export function nearestPoint(points: HistoryPoint[], at: number): number {
  let best = -1; let distance = Infinity;
  points.forEach((point, index) => { const next = Math.abs(Date.parse(point.at) - at); if (next < distance || next === distance && point.at === points[best]?.at) { best = index; distance = next; } });
  return best;
}
