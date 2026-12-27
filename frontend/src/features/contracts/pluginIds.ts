import { useQuery } from '@tanstack/react-query';
import { api } from '@/lib/api';
import { useActiveRevision, useObjectStorage } from '@/lib/queries';

export const pluginIdsKey = ['contract-identifiers'] as const;

export function usePluginIds() {
  const rows = useObjectStorage();
  const revision = useActiveRevision().data?.revision;
  const query = useQuery({
    queryKey: [...pluginIdsKey, revision],
    queryFn: ({ signal }) => api<Record<string, string>>('registry/contract-identifiers', { signal }),
    enabled: rows && revision != null,
  });
  return (key: string) => {
    if (!rows) return key;
    if (!query.data || query.isError) return undefined;
    return Object.hasOwn(query.data, key) ? query.data[key] : key;
  };
}
