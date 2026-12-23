import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useMemo } from 'react';
import { asArray, asObject, str } from '@/features/authoring/model';
import { api } from '@/lib/api';
import { isObject } from '@/lib/json';
import { useLive } from '@/lib/live-context';
import { useNow } from '@/lib/now';
import { useActiveExport } from '@/lib/queries';
import { barStart, dayAfter } from './barModel';
import { useLooks, withLooks } from './looks';
import { numbers, type Plan, type YearReport } from './model';
import { peopleOf } from './people';

const post = <T,>(body: unknown) => api<T>('day-phase/plan', { method: 'POST', body });
const WEIGHT = /^(summer|transition|winter)_\d+$/;

/** The day-phase contract and the weights saved in it. */
export function useDayContract() {
  const config = useActiveExport();
  const contract = asArray(config.data?.contracts).filter(isObject).find(row => row.type_id === 'day.phase' && row.enabled !== false);
  const saved = useMemo(() => numbers(Object.fromEntries(Object.entries(asObject(contract?.parameters)).filter(([name]) => WEIGHT.test(name)).map(([name, value]) => [name, String(value)]))), [contract]);
  return { loading: config.isPending, error: config.error, config: config.data ?? null, id: contract ? str(contract.contract_id) : '', parameters: asObject(contract?.parameters), saved };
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
  const plan = query.data?.available ? query.data : undefined;
  const envelope = contract.id ? live.contracts?.[contract.id] : undefined;
  const value = (name: string) => { const field = envelope?.fields?.[name]; return field && ['valid', 'held'].includes(field.status) && typeof field.value === 'string' ? field.value : undefined; };
  const phase = value('value');
  const index = plan && phase ? plan.phases.findIndex(row => row.phase === phase) : -1;
  return {
    contract, plan, now, live, phase,
    loading: contract.loading || query.isPending || (!!contract.id && live.contracts === null && !live.stale),
    error: contract.error ?? query.error,
    siteMissing: query.data?.available === false,
    index: index < 0 ? undefined : index,
    start: value('start'), end: value('end'),
    people: withLooks(peopleOf(contract.config, live.contracts, live.stale), looks),
  };
}
export type Today = ReturnType<typeof useToday>;
