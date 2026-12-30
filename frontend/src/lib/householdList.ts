import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from './api';

interface Stored<T> { version: number; items: T[] }

/** A small list the whole household shares. It is written as a whole, on top of the version you saw: a longer
 * edit keeps that version from its start, because the list is loaded again in between. */
export function useHouseholdList<T>(name: 'contract_filters' | 'colour_worlds' | 'tool_folders' | 'overview_pins', enabled = true) {
  const client = useQueryClient(); const key = ['household', name] as const; const path = `household/lists/${name}`;
  const query = useQuery({ queryKey: key, queryFn: () => api<Partial<Stored<T>>>(path), refetchInterval: 300_000, enabled });
  const save = useMutation({
    mutationFn: ({ version, items }: Stored<T>) => api<Stored<T>>(path, { method: 'PUT', body: { expected_version: version, items } }),
    onSuccess: stored => client.setQueryData(key, stored),
    // Another device may have been faster: show what is stored now.
    onError: () => client.invalidateQueries({ queryKey: key }),
  });
  return { items: query.data?.items ?? [], version: query.data?.version ?? 0, ready: query.isSuccess, failed: query.isError && !query.data, reload: query.refetch, save };
}
