import { useQuery } from '@tanstack/react-query';
import { api } from '@/lib/api';
import type { Entry } from '../CatalogPage';
import { useCatalog, useEntries } from './data';

/** One entry: its stored values with both revision marks, and how the list sees it. */
export interface EntryRead { content_revision: number; active_revision: number; row_version?: number | null; entry: Partial<Entry> | null; effective_classification: string; complete: boolean; class_values?: Entry['class_values']; effective_class_values?: Entry['effective_class_values']; master?: string | null }

export function useEntry() {
  const { catalog, catalogs, params } = useCatalog();
  const identity = params.get('identity') ?? '';
  const read = useQuery({
    queryKey: ['catalog-entries', 'one', catalog?.catalog_id, catalog?.version, identity],
    enabled: !!catalog && !!identity,
    queryFn: () => api<EntryRead>(`catalogs/entry?${new URLSearchParams({ catalog_id: catalog!.catalog_id, definition_version: String(catalog!.version), identity })}`),
  });
  const list = useEntries(catalog, { q: read.data?.entry?.key ?? '', enabled: !!read.data?.entry?.key });
  const row = list.data?.items.find(item => item.identity === identity);
  const stored = read.data?.entry;
  const entry: Entry | undefined = stored ? {
    ...stored, ...row, identity,
    class_values: read.data!.class_values ?? row?.class_values,
    effective_class_values: read.data!.effective_class_values ?? row?.effective_class_values,
    effective_classification: read.data!.effective_classification,
    master_key: stored.master_key ?? null,
  } as Entry : row;
  return { catalog, catalogs, identity, entry, read: read.data, loading: catalogs.isPending || read.isPending && !!identity, error: read.error };
}
