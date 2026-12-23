import { useMemo } from 'react';
import { useLive } from '@/lib/live-context';
import { POLL_MS, useActiveRevision, useHistory } from '@/lib/queries';
import { happened } from './happened';

export function useHappened({ activations = false }: { activations?: boolean } = {}) {
  const live = useLive(); const active = useActiveRevision();
  const contracts = useHistory('contracts', { limit: 200 }, true, POLL_MS); const observations = useHistory('observations', { limit: 100, compact: true }, true, POLL_MS);
  const started = useHistory('activations', { limit: 50 }, activations, POLL_MS);
  const config = active.data?.config;
  const events = useMemo(() => happened({
    config, connections: live.connectionEvents, history: contracts.data?.pages.flatMap(page => page.items), observations: observations.data?.pages.flatMap(page => page.items), activations: started.data?.pages.flatMap(page => page.items),
  }), [config, live.connectionEvents, contracts.data, observations.data, started.data]);
  return { events, pending: contracts.isPending && observations.isPending, failed: contracts.isError || observations.isError || started.isError, more: contracts.hasNextPage, loading: contracts.isFetchingNextPage, loadMore: () => contracts.fetchNextPage() };
}
