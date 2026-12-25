import { useEffect, useMemo, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '@/lib/api';
import { deepEqual } from '@/lib/json';
import type { Envelope, FieldStatus, FieldValue } from '@/lib/types';
import { usable, type HistoryPoint } from './historyModel';

/** What an answer came from: named by the server, put into words by the page. */
export type Cause =
  | { kind: 'source' | 'silent'; source_id: string }
  | { kind: 'song'; title: string | null; artist: string | null }
  | { kind: 'restart' | 'settings' | 'assignment' | 'time' | 'removed' };
export interface ChangePoint { at: string; status: FieldStatus | null; value: FieldValue['value']; quality: FieldValue['quality'] | null; reasons: string[]; cause?: number }
export interface FieldChanges { points: ChangePoint[]; /** Only striking numbers are listed; highest and lowest always are. */ thinned: boolean; /** Changes before this moment were too many to be sent. */ complete_from?: string }
export interface HistoryChanges {
  contract_id: string; since: string; until: string;
  fields: Record<string, FieldChanges>;
  gaps: { at: string; reason: string; until: string | null }[];
  causes: Cause[][];
  /** The last publication this history knows. */
  sequence: number;
}

const HOUR = 3_600_000;
const spoken = (point: ChangePoint | undefined) => point && [point.status, point.value, point.quality, point.reasons];
const pointOf = (field: FieldValue, at: string): ChangePoint => ({ at, status: field.status, value: field.value, quality: field.quality, reasons: field.reasons.map(reason => reason.code) });

/** Adds the answer on screen to a loaded history. The same publication never counts twice. */
export function appendPublication(history: HistoryChanges, envelope: Envelope): HistoryChanges {
  // The sequence decides, not the clock: browser and Prisma need not agree about the time.
  if (envelope.contract_id !== history.contract_id || envelope.publication_seq <= history.sequence) return history;
  const fields = { ...history.fields };
  for (const [name, field] of Object.entries(envelope.fields)) {
    const known = fields[name] ?? { points: [], thinned: false }; const point = pointOf(field, envelope.published_at);
    if (!deepEqual(spoken(known.points.at(-1)), spoken(point))) fields[name] = { ...known, points: [...known.points, point] };
  }
  return { ...history, fields, until: Date.parse(envelope.published_at) > Date.parse(history.until) ? envelope.published_at : history.until, sequence: envelope.publication_seq, gaps: history.gaps.map(gap => gap.until ? gap : { ...gap, until: envelope.published_at }) };
}

export const changesPath = (id: string, since: number, until: number) => `history/changes?${new URLSearchParams({ contract_id: id, since: new Date(since).toISOString(), until: new Date(until).toISOString() })}`;

const failedSince = new Map<string, number>();
/**
 * One loaded history per contract and period, shared by every view of it.
 * Going back to a period already loaded shows it at once; publications that arrived
 * while no view was open are fetched behind the picture that is already there.
 */
export function useHistoryChanges(id: string, envelope: Envelope | null, span: { hours: number } | { from: number }, enabled = true) {
  const client = useQueryClient(); const [slow, setSlow] = useState(false); const [stopped, setStopped] = useState(false);
  const hours = 'hours' in span ? span.hours : null; const from = 'from' in span ? span.from : null;
  const queryKey = useMemo(() => ['history-changes', id, hours === null ? `from-${from}` : `${hours}h`], [id, hours, from]);
  const query = useQuery({
    queryKey, enabled: enabled && !stopped, retry: false, staleTime: Infinity, refetchOnMount: false, refetchOnWindowFocus: false, refetchOnReconnect: false, refetchInterval: false,
    queryFn: ({ signal }) => { const until = Date.now(); return api<HistoryChanges>(changesPath(id, hours === null ? Math.min(from!, until - 1) : until - hours * HOUR, until), { signal }); },
  });
  const { data, isFetching, refetch } = query; const kept = useRef(data !== undefined); const later = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(later.current), []);
  useEffect(() => {
    if (!data || !envelope || !enabled) return;
    const missed = kept.current && envelope.publication_seq > data.sequence;
    kept.current = false;
    const before = data.fields;
    client.setQueriesData<HistoryChanges>({ queryKey: ['history-changes', id] }, old => old && appendPublication(old, envelope));
    if (missed) { void refetch(); return; }
    // What brought a new word about is known to the server only. Numbers move too often to ask each time.
    const next = client.getQueryData<HistoryChanges>(queryKey);
    if (!next || !Object.entries(next.fields).some(([name, field]) => field !== before[name] && typeof field.points.at(-1)?.value !== 'number')) return;
    clearTimeout(later.current);
    later.current = setTimeout(() => void refetch(), 1500);
  }, [client, data, enabled, envelope, id, queryKey, refetch]);
  const waiting = enabled && !stopped && query.isPending;
  // The first failed attempt after the last success, also when the view was left meanwhile.
  const broken = query.isError && !data; const failedAt = query.errorUpdatedAt;
  useEffect(() => {
    if (data) failedSince.delete(id);
    else if (broken && !failedSince.has(id)) failedSince.set(id, failedAt);
  }, [broken, data, failedAt, id]);
  const proof = useQuery({ queryKey: ['history-proof', id, failedAt], queryFn: ({ signal }) => api<{ tables: { name: string; rows: number }[] }>('history/storage', { signal }), enabled: broken, retry: false, staleTime: Infinity });
  useEffect(() => {
    if (!waiting) return;
    const timer = setTimeout(() => setSlow(true), 2500);
    return () => { clearTimeout(timer); setSlow(false); };
  }, [waiting]);
  return {
    changes: data ?? null, pending: waiting, slow: slow && waiting, stopped, failed: broken, fetching: isFetching,
    failedSince: failedSince.get(id) ?? failedAt,
    /** Asked and confirmed: what was recorded is still there. */
    safe: broken && !!proof.data?.tables?.some(table => table.name.startsWith('contract_state_history') && table.rows > 0),
    stop: () => { setStopped(true); void client.cancelQueries({ queryKey }); },
    retry: () => { if (stopped) setStopped(false); else void refetch(); },
  };
}

/** The changes of one value as points of its chart: state, interruption, and the state again. */
export function seriesPoints(history: HistoryChanges | null, name: string): HistoryPoint[] {
  const series = history?.fields[name]?.points ?? [];
  const points: HistoryPoint[] = series.map(point => ({
    at: point.at,
    field: point.status ? { status: point.status, value: point.value, quality: point.quality ?? 'healthy', reasons: point.reasons.map(code => ({ code, input: '', since: point.at })), evidence: [] } : null,
    ...(point.status ? {} : { reason: 'no_recording' }),
    causes: point.cause === undefined ? undefined : history!.causes[point.cause],
  }));
  const marks: HistoryPoint[] = [];
  for (const gap of history?.gaps ?? []) {
    // Answered at the same moment: nothing is missing, the interruption only explains an unknown answer.
    if (gap.until === gap.at && !points.some(point => point.at === gap.at && !usable(point.field))) continue;
    marks.push({ at: gap.at, field: null, reason: gap.reason });
    // Heard again with the same answer: no change, but the interruption ends here.
    const end = gap.until ? Date.parse(gap.until) : NaN;
    if (Number.isFinite(end) && !points.some(point => Date.parse(point.at) === end)) {
      const state = points.filter(point => Date.parse(point.at) < end).at(-1);
      if (state) marks.push({ at: gap.until!, field: state.field, again: true });
    }
  }
  const ordered = [...marks.filter(mark => !mark.field), ...points, ...marks.filter(mark => mark.field)]
    .map((point, index) => ({ point, index })).sort((a, b) => Date.parse(a.point.at) - Date.parse(b.point.at) || a.index - b.index).map(row => row.point);
  let reason: string | undefined;
  return ordered.map(point => { if (usable(point.field)) { reason = undefined; return point; } reason = point.reason ?? reason; return reason ? { ...point, reason } : point; });
}
