import { useState } from 'react';
import { useQueries, useQuery } from '@tanstack/react-query';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';
import { formatTime } from '@/lib/format';
import { Actions } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/controls';
import { Dialog } from '@/components/ui/dialog';
import { Field, Select } from '@/components/ui/form';
import { Empty, Notice, Spinner } from '@/components/ui/layout';
import { catalogLabel } from '../catalogLabels';
import { catalogKey } from '../pages/data';
import { readRows, rowChange, rowsRequest, type LibraryCatalog, type Title } from './data';
import { useLibraryWrite } from './LibraryWrite';

type View = 'deleted' | 'suggested';
interface Item { identity: string; title: string; artist: string; last_seen: string }
const PAGE = 100;
const tidyList = (catalog: LibraryCatalog, view: View, offset: number) => ({
  queryKey: ['catalog-entries', 'library-tidy', catalogKey(catalog), view, offset],
  queryFn: ({ signal }: { signal: AbortSignal }) => api<{ items: Item[]; total: number }>('catalogs/rows/tidy', {
    method: 'POST', signal, body: { catalog_id: catalog.catalog_id, definition_version: catalog.version, view, offset },
  }),
  staleTime: 0,
});

/** Deleted titles to bring back, and recorded texts that look like no title. Nothing goes by itself. */
export function Tidy({ catalogs, initial, onClose }: { catalogs: LibraryCatalog[]; initial?: LibraryCatalog; onClose: () => void }) {
  const writer = useLibraryWrite();
  const [chosen, setChosen] = useState(initial ? catalogKey(initial) : '');
  const [view, setView] = useState<View>('deleted');
  const [offset, setOffset] = useState(0);
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  // Every catalog tells how much it holds; without a choice the first one with entries shows.
  const totals = useQueries({ queries: catalogs.map(item => tidyList(item, view, 0)) });
  const filled = catalogs.find((_, index) => !!totals[index]?.data?.total);
  const catalog = catalogs.find(item => catalogKey(item) === chosen) ?? filled ?? catalogs[0]!;
  const list = useQuery(tidyList(catalog, view, offset));
  const items = list.data?.items ?? [];
  const show = (next: () => void) => { setPicked(new Set()); setError(''); next(); };
  const apply = async () => {
    setBusy(true);
    setError('');
    try {
      const rows = await readRows(catalog, [...picked]);
      const changes = rows.flatMap(row => {
        if (!row.entry) return [];
        const change = rowChange({ ...row.entry, identity: row.identity } as Title);
        return [{ ...change, tombstone: view === 'suggested', ...(view === 'suggested' ? { deleted: true } : {}) }];
      });
      await writer.check(catalog, {
        ...rowsRequest(catalog), changes,
        row_versions: Object.fromEntries(rows.map(row => [row.identity, row.row_version ?? null])),
      }, () => { setChosen(catalogKey(catalog)); setPicked(new Set()); setOffset(0); void list.refetch(); },
      failure => setError(describeError(failure)));
    } catch (failure) { setError(describeError(failure)); }
    finally { setBusy(false); }
  };
  const blocked = busy || writer.busy || !!writer.locked;
  return <Dialog open size="lg" title={t('mediathek.tidy')} description={t(`mediathek.tidyHelp.${view}`)}
    onOpenChange={shown => { if (!shown && !writer.busy) onClose(); }}
    footer={<><Button disabled={writer.busy} onClick={onClose}>{t('mediathek.back')}</Button>
      <Button variant="primary" disabled={blocked || !picked.size} onClick={() => void apply()}>
        {t(view === 'deleted' ? 'mediathek.restore' : 'mediathek.delete')}</Button></>}>
    <div className="space-y-3">
      <div className="grid gap-2 sm:grid-cols-2">
        <Field label={t('mediathek.tidyView')}>{props => <Select {...props} value={view}
          onChange={event => show(() => { setView(event.target.value as View); setOffset(0); })}>
          <option value="deleted">{t('mediathek.deletedView')}</option>
          <option value="suggested">{t('mediathek.suggestedView')}</option>
        </Select>}</Field>
        {catalogs.length > 1 && <Field label={t('mediathek.tidyCatalog')}>{props => <Select {...props} value={catalogKey(catalog)}
          onChange={event => show(() => { setChosen(event.target.value); setOffset(0); })}>
          {catalogs.map((item, index) => <option key={catalogKey(item)} value={catalogKey(item)}>
            {catalogLabel(item)} · {totals[index]?.data?.total ?? '…'}</option>)}
        </Select>}</Field>}
      </div>
      {error && <Notice tone="bad">{error}</Notice>}
      {list.isPending ? <Spinner /> : list.isError ? <Notice tone="bad">{describeError(list.error)}</Notice>
        : !items.length ? <Empty title={t(view === 'deleted' ? 'mediathek.noneDeleted' : 'mediathek.noneSuggested')} /> : <>
          <Actions>
            <Button disabled={blocked || items.every(item => picked.has(item.identity))}
              onClick={() => setPicked(new Set(items.map(item => item.identity)))}>{t('mediathek.pickAll')}</Button>
            <span role="status">{t('mediathek.selected', { count: picked.size })} · {t('mediathek.titleCount', { count: list.data.total })}</span>
          </Actions>
          <ul>{items.map(item => <li key={item.identity} className="flex items-center gap-2 border-t border-line py-1">
            <Checkbox label={<span className="sr-only">{item.title}</span>} disabled={blocked} checked={picked.has(item.identity)}
              onCheckedChange={checked => setPicked(current => {
                const next = new Set(current);
                if (checked) next.add(item.identity); else next.delete(item.identity);
                return next;
              })} />
            <span className="min-w-0 break-words">{item.title}
              <span className="block text-xs text-muted">{[item.artist, item.last_seen && formatTime(item.last_seen)].filter(Boolean).join(' · ')}</span></span>
          </li>)}</ul>
          {list.data.total > PAGE && <Actions>
            {offset > 0 && <Button onClick={() => show(() => setOffset(offset - PAGE))}>{t('mediathek.previousPage')}</Button>}
            {offset + PAGE < list.data.total && <Button onClick={() => show(() => setOffset(offset + PAGE))}>{t('alpha10.catalog.next')}</Button>}
          </Actions>}
        </>}
    </div>
  </Dialog>;
}
