import { useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router';
import { t } from '@/i18n';
import { api, ApiError, describeError } from '@/lib/api';
import { uuid } from '@/lib/uuid';
import { refreshRevisionViews } from '@/lib/queries';
import type { Catalog, Entry } from '../CatalogPage';
import type { ClassDefinition, ClassValue } from '../ClassFields';
import { classLabel } from '../ClassFields';

/** The same requests the full catalog care uses; these pages only show less at once. */
export const catalogKey = (catalog: Catalog) => `${catalog.catalog_id}@${catalog.version}`;
export const useManagedCatalogs = () => useQuery({ queryKey: ['managed-catalogs'], staleTime: 30_000, queryFn: () => api<Catalog[]>('catalogs') });

export function useCatalog() {
  const [params, setParams] = useSearchParams();
  const catalogs = useManagedCatalogs();
  const catalog = catalogs.data?.find(item => catalogKey(item) === params.get('catalog')) ?? catalogs.data?.[0];
  const choose = (key: string) => { const next = new URLSearchParams(params); next.set('catalog', key); setParams(next, { replace: true }); };
  return { catalog, catalogs, params, choose };
}

export interface CarePage { items: Entry[]; content_revision: number; next_cursor: string | null }
export function useEntries(catalog: Catalog | undefined, { q = '', view = 'all', after = '', enabled = true }: { q?: string; view?: string; after?: string; enabled?: boolean } = {}) {
  return useQuery({
    queryKey: ['catalog-entries', 'simple', catalog?.catalog_id, catalog?.version, q, view, after],
    enabled: !!catalog && enabled,
    queryFn: () => api<CarePage>(`catalogs/care?${new URLSearchParams({ catalog_id: catalog!.catalog_id, definition_version: String(catalog!.version), view, q, after, sort: 'title', grouped: 'false' })}`),
  });
}

/** "Ruhig" for a stored class value, in the words of the catalog. */
export const classWord = (catalog: Catalog, value: string | null | undefined) => value ? catalog.classification_schema.legend?.[value]?.display_name ?? value : t('ux.catalog.noClass');

export const dimensions = (catalog: Catalog): ClassDefinition[] => catalog.class_definitions ?? [];

/** The class that applies right now, over all class kinds of the catalog. */
export function effectiveText(catalog: Catalog, entry: Partial<Entry> & { effective_classification?: string }): string {
  const named = dimensions(catalog);
  if (!named.length) return classWord(catalog, entry.effective_classification);
  return named.map(definition => classLabel(definition, entry.effective_class_values?.[definition.class_key])).join(' · ');
}

export interface CareBody {
  catalog_id: string; definition_version: number; expected_active_revision: number; expected_content_revision: number;
  request_id: string; reason: string; action: string; identities: string[]; master?: string; classification?: string;
  class_key?: string; class_value?: ClassValue; confirm_class_change?: boolean;
}
export const careBody = (catalog: Catalog, revision: number, activeRevision: number, action: string, identities: string[], extra: Partial<CareBody> = {}): CareBody => ({
  catalog_id: catalog.catalog_id, definition_version: catalog.version, expected_active_revision: activeRevision, expected_content_revision: revision,
  request_id: uuid(), reason: t('b17.careReason'), action, identities, ...extra,
});

export interface Impact { affected_keys: number; affected_contracts: number; changes: Entry[] }
export interface Checked { body: CareBody; impact: Impact }

/** Check first, then save exactly what was checked. */
export function useCare() {
  const cache = useQueryClient();
  const [checked, setChecked] = useState<Checked | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const run = useRef(0);
  const preview = async (body: CareBody): Promise<Checked> => {
    try { return { body, impact: await api<Impact>('catalogs/care/preview', { method: 'POST', body, interactive: true }) }; }
    catch (failure) {
      // Changing the class of existing entries needs the person's yes: show the check with that warning.
      if (failure instanceof ApiError && failure.code === 'catalog_confirm_class_change' && !body.confirm_class_change) return preview({ ...body, confirm_class_change: true, request_id: uuid() });
      throw failure;
    }
  };
  const check = async (body: CareBody) => {
    const turn = ++run.current;
    setBusy(true); setError(''); setSaved(false);
    try { const next = await preview(body); if (turn === run.current) setChecked(next); }
    catch (failure) { if (turn === run.current) setError(describeError(failure)); }
    finally { if (turn === run.current) setBusy(false); }
  };
  const save = async () => {
    if (!checked || busy) return false;
    setBusy(true); setError('');
    try {
      await api('catalogs/care/write', { method: 'POST', body: checked.body, interactive: true });
      setChecked(null); setSaved(true);
      await refreshRevisionViews(cache, 'catalog');
      return true;
    } catch (failure) { setError(describeError(failure)); return false; }
    finally { setBusy(false); }
  };
  const reset = () => { run.current++; setChecked(null); setError(''); setBusy(false); };
  return { checked, busy, error, saved, check, save, reset };
}
