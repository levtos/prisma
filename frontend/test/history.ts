import type { Cause, ChangePoint, HistoryChanges } from '@/features/contracts/historyChanges';
import { seriesPoints } from '@/features/contracts/historyChanges';
import type { HistoryPoint } from '@/features/contracts/historyModel';
import type { FieldValue, HistoryItem } from '@/lib/types';

/** What the server makes of stored rows (tests/test_history_changes_postgres.py proves the real one). */
export function changesFrom(rows: HistoryItem[], gaps: HistoryItem[], contractId: string, since = 0, until = Date.now(), causeOf: (reference: string) => Cause | null = () => null): HistoryChanges {
  const at = (row: HistoryItem) => Date.parse(String(row.published_at));
  const own = rows.filter(row => row.contract_id === contractId && Number.isFinite(at(row)) && at(row) <= until)
    .sort((a, b) => at(a) - at(b) || Number(a.publication_seq ?? 0) - Number(b.publication_seq ?? 0));
  const early = own.filter(row => at(row) < since).slice(-1);
  const result: HistoryChanges = { contract_id: contractId, since: new Date(since).toISOString(), until: new Date(until).toISOString(), sequence: Number(own.at(-1)?.publication_seq ?? 0), fields: {}, gaps: [], causes: [] };
  const evidence = new Map<string, string[]>();
  for (const row of [...early, ...own.filter(item => at(item) >= since)]) for (const [name, field] of Object.entries((row.fields ?? {}) as unknown as Record<string, FieldValue>)) {
    const series = result.fields[name] ??= { points: [], thinned: false }; const last = series.points.at(-1);
    const point: ChangePoint = { at: String(row.published_at), status: field.status, value: field.value, quality: field.quality, reasons: (field.reasons ?? []).map(reason => reason.code) };
    const key = (item: ChangePoint) => JSON.stringify([item.status, item.value, item.quality, item.reasons]);
    const before = evidence.get(name) ?? []; evidence.set(name, field.evidence ?? []);
    if (last && key(last) === key(point)) continue;
    const causes = (field.evidence ?? []).filter(reference => !before.includes(reference)).map(causeOf).filter((cause): cause is Cause => !!cause);
    if (causes.length) { point.cause = result.causes.length; result.causes.push(causes); }
    series.points.push(point);
  }
  result.gaps = gaps.filter(gap => Number.isFinite(Date.parse(String(gap.at))) && Date.parse(String(gap.at)) <= until)
    .map(gap => ({ at: String(gap.at), reason: String(gap.reason ?? 'history_gap'), until: own.map(row => String(row.published_at)).find(moment => Date.parse(moment) >= Date.parse(String(gap.at))) ?? null }))
    .filter(gap => Date.parse(gap.at) >= since || !gap.until || Date.parse(gap.until) > since);
  return result;
}

export const pointsOf = (rows: HistoryItem[], contractId: string, name: string, gaps: HistoryItem[] = []): HistoryPoint[] => seriesPoints(changesFrom(rows, gaps, contractId, 0, Date.parse('2100-01-01')), name);
