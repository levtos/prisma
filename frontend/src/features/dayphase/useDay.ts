import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useMemo } from 'react';
import { useSearchParams } from 'react-router';
import { api } from '@/lib/api';
import { useLive } from '@/lib/live-context';
import { useNow } from '@/lib/now';
import { useActiveExport } from '@/lib/queries';
import { barStart, dayAfter } from './barModel';
import { useLooks, withLooks } from './looks';
import { numbers, type Plan, type YearReport } from './model';
import { dayAt, ownDays, phaseContracts } from './ownDay';
import { peopleOf } from './people';

const post = <T,>(body: unknown) => api<T>('day-phase/plan', { method: 'POST', body });
const WEIGHT = /^(summer|transition|winter)_\d+$/;

/** The day-phase contract in force, built in or your own, and the weights saved in it. */
export function useDayContract() {
  const config = useActiveExport();
  const live = useLive();
  const [params] = useSearchParams();
  const all = useMemo(() => phaseContracts(config.data, live.contracts), [config.data, live.contracts]);
  const contract = all.find(row => row.id === params.get('contract')) ?? all[0];
  const saved = useMemo(() => contract?.own ? {} : numbers(Object.fromEntries(Object.entries(contract?.parameters ?? {}).filter(([name]) => WEIGHT.test(name)).map(([name, value]) => [name, String(value)]))), [contract]);
  return { loading: config.isPending, error: config.error, config: config.data ?? null, all, own: contract?.own === true, id: contract?.id ?? '', parameters: contract?.parameters ?? {}, saved };
}

/** One operating day. The server calculates it with exactly the weights it is given. */
export const dayQuery = (date: string, parameters: Record<string, number>) => ({ queryKey: ['day-phase', 'plan', date, JSON.stringify(parameters)], queryFn: () => post<Plan>({ kind: 'day', ...(date ? { date } : {}), parameters }) });
export const useDayPlan = (date: string, parameters: Record<string, number>, options: { enabled?: boolean; keep?: boolean } = {}) =>
  useQuery({ ...dayQuery(date, parameters), enabled: options.enabled ?? true, placeholderData: options.keep ? keepPreviousData : undefined });
export const useYearReport = (year: number, parameters: Record<string, number>, enabled: boolean) =>
  useQuery({ queryKey: ['day-phase', 'year', year, JSON.stringify(parameters)], queryFn: () => post<YearReport>({ kind: 'year', year, parameters }), enabled, staleTime: Infinity, retry: false });

const berlinDate = (at: number) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Berlin' }).format(at);

/** Everything the "today" blocks show: the running phase comes only from the contract. */
export function useToday() {
  const contract = useDayContract();
  const live = useLive();
  const now = useNow();
  const { looks } = useLooks();
  const calendar = useDayPlan(berlinDate(now), contract.saved, { enabled: !contract.loading, keep: true });
  // Before the first phase begins, yesterday's operating day is still running.
  const early = calendar.data?.available === true && now < barStart(calendar.data);
  const before = useDayPlan(calendar.data?.available ? dayAfter(calendar.data.date, -1) : '', contract.saved, { enabled: early });
  const query = early ? before : calendar;
  const envelope = contract.id ? live.contracts?.[contract.id] : undefined;
  const list = contract.own ? envelope?.fields?.phases : undefined;
  const days = useMemo(() => list && ['valid', 'held'].includes(list.status) ? ownDays(list.value) : [], [list]);
  const running = dayAt(days, now);
  // An own rule names its phases itself. The sun stands above the bar as a fact of the day, where it is known.
  const sun = [calendar.data, before.data].find(day => day?.available && day.date === running?.date);
  const plan = contract.own ? running && { ...running, sunrise: sun?.sunrise ?? '', sunset: sun?.sunset ?? '' } : query.data?.available ? query.data : undefined;
  const value = (name: string) => { const field = envelope?.fields?.[name]; return field && ['valid', 'held'].includes(field.status) && typeof field.value === 'string' ? field.value : undefined; };
  const listed = contract.own ? running?.phases.find(row => now >= Date.parse(row.start) && now < Date.parse(row.end)) : undefined;
  const phase = listed?.phase ?? value('value');
  const index = plan && phase ? plan.phases.findIndex(row => row.phase === phase) : -1;
  return {
    contract, plan, days, now, live, phase,
    loading: contract.loading || !contract.own && query.isPending || (!!contract.id && live.contracts === null && !live.stale),
    error: contract.error ?? (contract.own ? null : query.error),
    siteMissing: !contract.own && query.data?.available === false,
    index: index < 0 ? undefined : index,
    start: listed?.start ?? value('start'), end: listed?.end ?? value('end'),
    people: withLooks(peopleOf(contract.config, live.contracts, live.stale), looks),
  };
}
export type Today = ReturnType<typeof useToday>;
