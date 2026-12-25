import { useMemo } from 'react';
import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '@/lib/api';
import { useLive } from '@/lib/live-context';
import { useNow } from '@/lib/now';
import { POLL_MS, useActiveRevision, useHistory } from '@/lib/queries';
import type { HistoryItem } from '@/lib/types';
import { midnight } from '@/lib/when';
import { happened } from './happened';

/** Everything that happened in a time, without the repetitions in between; `edge` is what was true before it. */
interface EventWindow { since: string; until: string; contracts: HistoryItem[]; sources: HistoryItem[]; edge: { contracts: HistoryItem[]; sources: HistoryItem[] }; earlier: boolean }
const EMPTY_DAYS = 14;
const load = (since: number, until: number, signal?: AbortSignal) => api<EventWindow>(`history/events?${new URLSearchParams({ since: new Date(since).toISOString(), until: new Date(until).toISOString() })}`, { signal });
const together = (old: HistoryItem[], more: HistoryItem[]) => [...new Map([...old, ...more].map(row => [row.id, row])).values()];

/** Today, kept up to date with only what is new, and the days before it on request. */
export function useEventHistory() {
  const client = useQueryClient(); const start = midnight(useNow());
  const today = useQuery({
    queryKey: ['events', start], retry: false, refetchInterval: POLL_MS,
    queryFn: async ({ signal }) => {
      const known = client.getQueryData<EventWindow>(['events', start]); const until = Date.now();
      if (!known) return load(start, Math.max(until, start + 1), signal);
      const from = Date.parse(known.until); if (until <= from) return known;
      const next = await load(from, until, signal);
      return { ...known, until: next.until, contracts: together(known.contracts, next.contracts), sources: together(known.sources, next.sources) };
    },
  });
  const older = useInfiniteQuery({
    queryKey: ['events-before', today.data?.since], enabled: false, retry: false, staleTime: Infinity,
    initialPageParam: 0, getNextPageParam: (last: EventWindow) => last.earlier ? Date.parse(last.since) : undefined,
    queryFn: async ({ pageParam, signal }) => {
      let until = pageParam || Date.parse(today.data!.since);
      for (let day = 0; ; day++) {
        const page = await load(midnight(until - 1), until, signal);
        if (page.contracts.length || page.sources.length || !page.earlier || day >= EMPTY_DAYS) return page;
        until = Date.parse(page.since);
      }
    },
  });
  const { data } = today; const before = older.data?.pages;
  const rows = useMemo(() => {
    const pages = [...before ?? []].reverse().concat(data ?? []); const oldest = pages[0];
    const all = (kind: 'contracts' | 'sources') => [...oldest?.edge[kind].map(row => ({ ...row, edge: true })) ?? [], ...pages.reduce<HistoryItem[]>((result, page) => together(result, page[kind]), [])];
    return { contracts: all('contracts'), sources: all('sources') };
  }, [data, before]);
  return {
    ...rows, pending: today.isPending, failed: today.isError || older.isError, loading: older.isFetching,
    more: before ? older.hasNextPage : !!data?.earlier, loadMore: () => before ? older.fetchNextPage() : older.refetch(),
  };
}

export function useHappened({ activations = false }: { activations?: boolean } = {}) {
  const live = useLive(); const active = useActiveRevision(); const history = useEventHistory();
  const started = useHistory('activations', { limit: 50 }, activations, POLL_MS);
  const config = active.data?.config;
  const events = useMemo(() => happened({
    config, connections: live.connectionEvents, history: history.contracts, observations: history.sources, activations: started.data?.pages.flatMap(page => page.items),
  }), [config, live.connectionEvents, history.contracts, history.sources, started.data]);
  return { events, pending: history.pending, failed: history.failed || started.isError, more: history.more, loading: history.loading, loadMore: history.loadMore };
}
