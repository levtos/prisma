import { useId, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useLocation } from 'react-router';
import { ChevronDown, ChevronRight, Film, Gamepad2, LibraryBig, ListVideo, Music, Radio, Tv, type LucideIcon } from 'lucide-react';
import { t } from '@/i18n';
import { api, ApiError, describeError } from '@/lib/api';
import { formatTime } from '@/lib/format';
import { useRouteFilters } from '@/lib/route-filters';
import { cn } from '@/lib/utils';
import { Actions, ButtonLink, Card, IconBox, PageHead, SearchField } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/controls';
import { Dialog } from '@/components/ui/dialog';
import { Field, Select } from '@/components/ui/form';
import { Empty, Notice, Spinner } from '@/components/ui/layout';
import { classLabel } from '../ClassFields';
import { catalogLabel } from '../catalogLabels';
import { catalogKey, classWord } from '../pages/data';
import {
  allMatches, appLabel, artistOf, catalogParams, deviceLabel, kindLabel, nameOf, owners, PAGE_SIZES, rememberPageSize, storedPageSize, titleId, titleLink, titleOwner,
  useFamily, useSearchText, useTitles, type Filters, type Kind, type LibraryCatalog, type Title,
} from './data';
import { className } from './fields';
import { BulkEdit } from './BulkEdit';
import { Tidy } from './Tidy';
import { useLibraryWrite } from './LibraryWrite';

const categories: { id: string; kinds: Kind[]; icon: LucideIcon }[] = [
  { id: '', kinds: [], icon: LibraryBig },
  { id: 'series', kinds: ['series'], icon: ListVideo },
  { id: 'movie', kinds: ['movie'], icon: Film },
  { id: 'music,music_video', kinds: ['music', 'music_video'], icon: Music },
  { id: 'game', kinds: ['game'], icon: Gamepad2 },
  { id: 'radio', kinds: ['radio'], icon: Radio },
  { id: 'other,youtube_video,live_tv,trailer,bonus,adult,unknown', kinds: ['other', 'youtube_video', 'live_tv', 'trailer', 'bonus', 'adult', 'unknown'], icon: Tv },
];
const categoryLabel = (id: string) => t(`mediathek.category.${id.split(',')[0] || 'all'}`);
const words = new Intl.NumberFormat('de-DE');
const sorted = (values: Map<string, string>) => [...values].sort((a, b) => a[1].localeCompare(b[1], 'de'));
const listColumns = 'grid min-w-0 items-center gap-x-2 gap-y-1 px-2 py-1.5 sm:px-3 lg:grid-cols-[minmax(14rem,2.4fr)_minmax(5rem,0.65fr)_minmax(6rem,0.8fr)_minmax(8rem,1fr)_minmax(6rem,1fr)]';
const optionText = (values: Map<string, string>, current: string) => sorted(
  current && !values.has(current) ? new Map([...values, [current, t('mediathek.kind.unknown')]]) : values,
);

export default function LibraryHome({ catalogs }: { catalogs: LibraryCatalog[] }) {
  const { field, update, params } = useRouteFilters();
  const [query, setQuery] = field('q', '');
  const [category, setCategory] = field('art', '');
  const [app, setApp] = field('app', '');
  const [scope, setScope] = field('scope', '');
  const [sort, setSort] = field('sort', 'title');
  const [view, setView] = field('view', 'all');
  const catalog = catalogs.find(item => catalogKey(item) === params.get('catalog'));
  const [after, setAfter] = field('after', '');
  const q = useSearchText(query);
  const writer = useLibraryWrite();
  const filters = { q, media_kind: category, app, scope, sort: sort === 'newest' ? sort : 'title', view: view === 'open' ? view : 'all' };
  const [size, setSize] = useState(storedPageSize);
  const page = useTitles(catalog, { ...filters, after, limit: size }, q === query);
  const [suggestions, setSuggestions] = useState(false);
  const [selection, setSelection] = useState<Title[]>([]);
  const [bulk, setBulk] = useState(false);
  const [tidy, setTidy] = useState(false);
  const [selectionNotice, setSelectionNotice] = useState('');
  const byKey = owners(catalogs);
  // "All matches" reads page by page; a changed filter makes its answer worthless.
  const collecting = useRef<AbortController | null>(null);
  const [busyCollecting, setBusyCollecting] = useState(false);
  const stopCollecting = () => { collecting.current?.abort(); collecting.current = null; setBusyCollecting(false); };
  const changeFilter = (set: (value: string) => void, value: string) => {
    stopCollecting();
    setSelection([]);
    setSelectionNotice('');
    setAfter('');
    set(value);
  };
  const apps = new Map<string, string>();
  const devices = new Map<string, string>();
  for (const item of page.data?.title_scopes ?? []) {
    if (item.app && item.app_name) apps.set(item.app, item.app_name);
    devices.set(item.scope, deviceLabel(item.scope, byKey.get(titleOwner(item))));
  }
  for (const key of page.data?.filter_values?.app ?? []) {
    if (!apps.has(key)) apps.set(key, page.data?.app_labels?.[key] || t('mediathek.noApp'));
  }
  for (const key of page.data?.filter_values?.scope ?? []) {
    if (!devices.has(key)) devices.set(key, deviceLabel(key, catalog));
  }
  const total = page.data?.matching_entries ?? page.data?.items.length;
  const counts = page.data?.title_counts;
  const bulkCatalog = selection[0] ? byKey.get(titleOwner(selection[0])) : undefined;
  const changePage = (cursor: string) => { stopCollecting(); setSelection([]); setAfter(cursor); };
  const visible = page.data?.items.filter(row => row.matches_filter !== false) ?? [];
  const selectedIds = new Set(selection.map(titleId));
  const toggle = (row: Title, checked: boolean) => {
    setSelectionNotice('');
    setSelection(previous => checked ? [...previous.filter(item => titleId(item) !== titleId(row)), row] :
      previous.filter(item => titleId(item) !== titleId(row)));
  };
  const activeCategory = categories.find(item => item.id === category);
  const everyVisible = visible.length > 0 && visible.every(row => selectedIds.has(titleId(row)));
  const matches = page.data?.matching_entries ?? page.data?.total ?? 0;
  const pickVisible = () => {
    setSelectionNotice('');
    setSelection(previous => [...previous, ...visible.filter(row => !previous.some(item => titleId(item) === titleId(row)))]);
  };
  const pickMatches = async () => {
    stopCollecting();
    const control = new AbortController();
    collecting.current = control;
    setBusyCollecting(true);
    setSelectionNotice('');
    try {
      const found = await allMatches(catalog, filters, control.signal);
      if (!control.signal.aborted) setSelection(found);
    } catch (failure) {
      if (!control.signal.aborted) setSelectionNotice(describeError(failure));
    } finally {
      if (collecting.current === control) stopCollecting();
    }
  };
  const limit = page.data?.limit ?? Number(size);
  const pages = Math.max(1, Math.ceil((page.data?.total ?? 0) / limit));
  const lostCursor = page.error instanceof ApiError && page.error.code === 'catalog_page_invalid';
  return <>
    <PageHead title={t('mediathek.title')} sub={t('mediathek.sub')} action={<ButtonLink to="/mediathek/apps" primary>{t('mediathek.appsDevices')}</ButtonLink>} />
    <div className="mb-5 grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-7">
      {categories.map(item => {
        const count = counts && (item.kinds.length ? item.kinds.reduce((total, key) => total + (counts[key] ?? 0), 0) : Object.values(counts).reduce((a, b) => a + b, 0));
        return <Button key={item.id}
          aria-pressed={view !== 'open' && category === item.id} className="!justify-start gap-2 text-left aria-pressed:border-accent aria-pressed:bg-soft"
          onClick={() => { changeFilter(setCategory, item.id); setView('all'); }}>
          <IconBox icon={item.icon} /><span className="min-w-0 text-left"><span className="block">{categoryLabel(item.id)}</span>
            {count !== undefined && <span className="block text-xs">{t('mediathek.titleCount', { count: words.format(count) })}</span>}</span>
        </Button>;
      })}
    </div>
    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
      <h2 className="ux-h2">{view === 'open' ? t('mediathek.open') : activeCategory?.id ? categoryLabel(activeCategory.id) : t('mediathek.allTitles')}</h2>
      <Actions>
        <Button aria-pressed={view === 'open'} onClick={() => changeFilter(setView, view === 'open' ? 'all' : 'open')}>{t('mediathek.open')}</Button>
        <Button disabled={!!writer.locked || !catalogs.length} onClick={() => setSuggestions(true)}>{t('mediathek.similar')}</Button>
        <Button disabled={!catalogs.length} onClick={() => setTidy(true)}>{t('mediathek.tidy')}</Button>
      </Actions>
    </div>
    <div className="mb-4 grid items-end gap-2 sm:grid-cols-2 xl:grid-cols-[2fr_1fr_1fr_1fr]">
      <SearchField label={t('mediathek.search')} value={query} maxLength={1024} onChange={event => changeFilter(setQuery, event.target.value)} />
      <Field label={t('mediathek.filterApp')}>{props => <Select {...props} value={app} onChange={event => changeFilter(setApp, event.target.value)}>
        <option value="">{t('mediathek.allApps')}</option>
        {optionText(apps, app).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </Select>}</Field>
      <Field label={t('mediathek.filterDevice')}>{props => <Select {...props} value={scope} onChange={event => changeFilter(setScope, event.target.value)}>
        <option value="">{t('mediathek.allDevices')}</option>
        {optionText(devices, scope).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </Select>}</Field>
      <Field label={t('mediathek.order')}>{props => <Select {...props} value={sort} onChange={event => changeFilter(setSort, event.target.value)}>
        <option value="title">{t('mediathek.orderTitle')}</option><option value="newest">{t('mediathek.latest')}</option>
      </Select>}</Field>
    </div>
    {catalog && <p className="mb-3 flex flex-wrap items-center gap-2">
      {catalogLabel(catalog)} <Button variant="ghost" onClick={() => { setSelection([]); update({ catalog: undefined, after: undefined }); }}>{t('mediathek.allDevices')}</Button>
    </p>}
    {writer.locked && catalogs.length > 0 && <Notice tone="warn" className="mb-3">{writer.locked}</Notice>}
    {page.isPending || q !== query ? <Card><Spinner /></Card> : page.isError ? <Notice tone="bad">
      {describeError(page.error)} {lostCursor && after ? <Button onClick={() => setAfter('')}>{t('alpha10.catalog.first')}</Button>
        : <Button onClick={() => void page.refetch()}>{t('mediathek.retry')}</Button>}
    </Notice> : !page.data.items.length ? <Card><Empty title={query || app || scope || category ? t('mediathek.noMatch') : t(view === 'open' ? 'mediathek.noneOpen' : 'mediathek.empty')}
      action={query || app || scope || category ? <Button onClick={() => { stopCollecting(); setSelection([]); update({ q: '', app: '', scope: '', art: '', after: '' }); }}>{t('mediathek.clearFilters')}</Button>
        : <ButtonLink to="/mediathek/apps" primary>{t('mediathek.appsDevices')}</ButtonLink>} /></Card>
      : <>
        <Actions className="mb-2">
          <Button disabled={!!writer.locked || !visible.length || everyVisible} onClick={pickVisible}>{t('mediathek.pickAll')}</Button>
          {(pages > 1 || matches > visible.length) && <Button disabled={!!writer.locked || busyCollecting} onClick={() => void pickMatches()}>
            {t('mediathek.pickMatches', { count: words.format(matches) })}</Button>}
          {busyCollecting && <span role="status">{t('mediathek.collecting')}</span>}
          {!!selection.length && <>
            <span role="status">{t('mediathek.selected', { count: words.format(selection.length) })}</span>
            <Button variant="primary" disabled={!!writer.locked || busyCollecting} onClick={() => {
              if (bulkCatalog && selection.every(row => titleOwner(row) === catalogKey(bulkCatalog))) setBulk(true);
              else setSelectionNotice(t('mediathek.sameCatalog'));
            }}>{t('mediathek.bulk')}</Button>
            <Button onClick={() => { stopCollecting(); setSelectionNotice(''); setSelection([]); }}>{t('mediathek.clearSelection')}</Button>
          </>}
        </Actions>
        {selectionNotice && <Notice tone="warn" className="mb-3">{selectionNotice}</Notice>}
        <Card pad={false}>
          <div className={cn(listColumns, 'hidden text-xs font-semibold text-muted lg:grid')}>
            <span className="pl-20">{t('mediathek.titleField')}</span><span>{t('mediathek.mediaKind')}</span>
            <span>{t('mediathek.app')}</span><span>{t('mediathek.latest')}</span><span>{t('mediathek.own')}</span>
          </div>
          <ul aria-label={t('mediathek.allTitles')}>
            {page.data.items.map(row => {
              const owner = byKey.get(titleOwner(row));
              return <Family key={titleId(row)} row={row} catalog={owner} filters={filters}
                selected={selectedIds} toggle={toggle} locked={!!writer.locked} />;
            })}
          </ul>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line p-3">
            <span role="status">{t('mediathek.titleCount', { count: words.format(total ?? 0) })}
              {' · '}{t('mediathek.pageOf', { page: words.format(Math.floor((page.data.offset ?? 0) / limit) + 1), pages: words.format(pages) })}</span>
            <Field label={t('mediathek.pageSize')}>{props => <Select {...props} value={size} onChange={event => {
              rememberPageSize(event.target.value);
              setSize(event.target.value);
              changePage('');
            }}>{PAGE_SIZES.map(value => <option key={value} value={value}>{value}</option>)}</Select>}</Field>
            <Actions>
              {after && <Button onClick={() => changePage('')}>{t('alpha10.catalog.first')}</Button>}
              {page.data.previous_cursor && <Button onClick={() => changePage(page.data!.previous_cursor!)}>{t('mediathek.previousPage')}</Button>}
              {page.data.next_cursor && <Button onClick={() => changePage(page.data!.next_cursor!)}>{t('alpha10.catalog.next')}</Button>}
            </Actions>
          </div>
        </Card>
      </>}
    {tidy && <Tidy catalogs={catalogs} initial={catalog} onClose={() => setTidy(false)} />}
    {bulk && bulkCatalog && <BulkEdit selection={selection} catalog={bulkCatalog} onClose={() => setBulk(false)}
      onSaved={() => setSelection([])} />}
    {suggestions && <Suggestions catalogs={catalogs} initial={catalog} onClose={() => setSuggestions(false)}
      onSelect={rows => { stopCollecting(); setSuggestions(false); setSelection(rows); setSelectionNotice(''); }} />}
  </>;
}

type SelectRow = (row: Title, selected: boolean) => void;
interface LineProps { row: Title; catalog?: LibraryCatalog; selected: Set<string>; toggle: SelectRow; locked: boolean }
function TitleLine({ row, catalog, selected, toggle, locked, fold }: LineProps & { fold?: React.ReactNode }) {
  const { pathname, search } = useLocation();
  const label = nameOf(row);
  const own = (catalog?.class_definitions ?? []).filter(definition => row.class_origins?.[definition.class_key] === 'explicit')
    .map(definition => `${className(definition)} · ${classLabel(definition, row.effective_class_values?.[definition.class_key])}`);
  if (row.classification && catalog) own.push(classWord(catalog, row.classification));
  if (row.media_kind_origin === 'explicit') own.push(kindLabel(row.media_kind));
  if (Object.keys(row.unavailable_class_values ?? {}).length) own.push(t('mediathek.lightMissingShort'));
  const isFamily = !!row.variant_count && !row.master_identity;
  const when = formatTime(isFamily ? row.family_last_seen || row.last_seen : row.last_seen);
  const count = isFamily ? row.family_seen_count ?? row.seen_count : row.seen_count;
  const seen = count === undefined ? when : `${when} · ${t(count === 1 ? 'mediathek.seenOnce' : 'mediathek.seenTimes', { count: words.format(count) })}`;
  return <div className={cn(listColumns, 'border-t border-line')}>
    <div className="flex min-w-0 items-center gap-1">
      <div className="flex min-w-9 shrink-0 justify-center">
        <Checkbox label={<span className="sr-only">{label}</span>} disabled={locked || !row.master_identity && row.matches_filter === false}
          checked={selected.has(titleId(row))} onCheckedChange={checked => toggle(row, checked)} />
      </div>
      {fold}
      <div className="min-w-0 flex-1">
        <Link className="flex min-h-11 items-center gap-1.5 py-1 font-semibold [overflow-wrap:anywhere] hover:underline"
          to={titleLink(row)} state={{ libraryBack: pathname + search }}>
          {label}<ChevronRight size={16} className="shrink-0 text-muted" aria-hidden="true" />
        </Link>
        {row.media_kind === 'series' && row.catalog_metadata?.media_episode !== undefined &&
          <p className="text-xs text-muted">{t('mediathek.episodeNumber', { number: row.catalog_metadata.media_episode })}</p>}
        {artistOf(row) && row.media_kind !== 'game' && <p className="break-words text-xs text-muted">{artistOf(row)}</p>}
        <p className="break-words text-xs text-muted lg:hidden">{kindLabel(row.media_kind)} · {appLabel(row)} · {seen}</p>
        <p className="break-words text-xs text-muted lg:hidden">{own.join(' · ') || (row.review_status === 'open' ? t('mediathek.openMark') : '')}</p>
      </div>
    </div>
    <span className="hidden break-words text-sm lg:block">{kindLabel(row.media_kind)}</span>
    <span className="hidden break-words text-sm lg:block">{appLabel(row)}</span>
    <span className="hidden break-words text-sm lg:block">{seen}</span>
    <span className="hidden break-words text-sm lg:block">{own.join(' · ') || (row.review_status === 'open' ? t('mediathek.openMark') : '–')}</span>
  </div>;
}

function Family(props: LineProps & { filters: Filters }) {
  const { row, catalog, filters } = props;
  const [open, setOpen] = useState<boolean>();
  const expanded = open ?? (!!filters.q && !!row.matching_variant_count);
  const id = useId();
  return <li>
    {/* Every main line keeps the arrow's width, so only what sits under a title is indented. */}
    <TitleLine {...props} fold={!!row.variant_count && catalog ? <Button size="icon" variant="ghost" aria-expanded={expanded} aria-controls={expanded ? id : undefined}
      aria-label={t('mediathek.expand', { name: nameOf(row) })} onClick={() => setOpen(!expanded)}>
      {expanded ? <ChevronDown size={18} aria-hidden="true" /> : <ChevronRight size={18} aria-hidden="true" />}
    </Button> : <span className="size-11 shrink-0" aria-hidden="true" />} />
    {expanded && catalog && <div id={id} className="ml-3 border-l border-line sm:ml-8">
      <FamilyChildren {...props} catalog={catalog} />
    </div>}
  </li>;
}

function FamilyChildren(props: LineProps & { catalog: LibraryCatalog; filters: Filters }) {
  const { catalog, row, filters } = props;
  const [after, setAfter] = useState('');
  const { sort: _sort, ...matching } = filters;
  const current = useFamily(catalog, row.identity, { ...matching, library: 'true', after, sort: row.media_kind === 'series' ? 'series' : 'identity' }, true);
  if (current.isPending) return <Spinner />;
  if (current.isError) return <Notice tone="bad">{describeError(current.error)} <Button onClick={() => void current.refetch()}>{t('mediathek.retry')}</Button></Notice>;
  const variants = current.data.variants;
  const render = (items: Title[]) => <ul>{items.map(child => <li key={titleId(child)}><TitleLine {...props} row={child} /></li>)}</ul>;
  const seasons = new Map<number | undefined, Title[]>();
  if (row.media_kind === 'series') {
    for (const title of variants) {
      const season = title.catalog_metadata?.media_season;
      const group = seasons.get(season) ?? [];
      seasons.set(season, [...group, title]);
    }
  }
  return <div>
    {!variants.length && <p className="px-3 py-2 text-sm text-muted">{t('mediathek.noMatch')}</p>}
    {row.media_kind === 'series' ? [...seasons].map(([season, titles]) => season === undefined
      // Without a season there is nothing to group; the titles simply follow.
      ? <div key="none" className="ml-2 sm:ml-5">{render(titles)}</div>
      : <Season key={season} season={season} open={!!filters.q} count={titles.length}>{render(titles)}</Season>) : render(variants)}
    {(after || current.data.next_cursor) && <Actions className="px-3 py-1">
      {after && <Button onClick={() => setAfter('')}>{t('alpha10.catalog.first')}</Button>}
      {current.data.next_cursor && <Button onClick={() => setAfter(current.data!.next_cursor!)}>{t('alpha10.catalog.next')}</Button>}
    </Actions>}
  </div>;
}
function Season({ season, open, count, children }: { season: number; open: boolean; count: number; children: React.ReactNode }) {
  const [expanded, setExpanded] = useState(open);
  const id = useId();
  return <div className="border-t border-line">
    <Button className="ml-2" variant="ghost" aria-expanded={expanded} aria-controls={expanded ? id : undefined} onClick={() => setExpanded(!expanded)}>
      {expanded ? <ChevronDown size={16} aria-hidden="true" /> : <ChevronRight size={16} aria-hidden="true" />}
      {t('mediathek.seasonNumber', { number: season })} · {t(count === 1 ? 'mediathek.oneEpisode' : 'mediathek.episodeCount', { count })}
    </Button>
    {expanded && <div id={id} className="ml-2 border-l border-line sm:ml-5">{children}</div>}
  </div>;
}

function Suggestions({ catalogs, initial, onSelect, onClose }: {
  catalogs: LibraryCatalog[]; initial?: LibraryCatalog; onSelect: (selection: Title[]) => void; onClose: () => void;
}) {
  const [key, setKey] = useState(catalogKey(initial ?? catalogs[0]!));
  const [picked, setPicked] = useState<Title[]>([]);
  const catalog = catalogs.find(item => catalogKey(item) === key);
  const queue = useQuery({
    queryKey: ['catalog-entries', 'library-similar', key],
    enabled: !!catalog,
    queryFn: ({ signal }) => api<{ groups: { members: Title[] }[] }>(`catalogs/care/queue?${new URLSearchParams({ ...catalogParams(catalog), signal_type: 'title', library: 'true' })}`, { signal }),
  });
  const selected = new Set(picked.map(titleId));
  return <Dialog open size="lg" title={t('mediathek.similar')} description={t('mediathek.similarHelp')}
    onOpenChange={shown => { if (!shown) onClose(); }}
    footer={<><Button onClick={onClose}>{t('mediathek.cancel')}</Button>
      <Button variant="primary" disabled={!picked.length} onClick={() => onSelect(picked)}>{t('mediathek.useSelection')}</Button></>}>
    {catalogs.length > 1 && <Field label={t('mediathek.device')}>{props => <Select {...props} value={key}
      onChange={event => { setKey(event.target.value); setPicked([]); }}>
      {catalogs.map(item => <option key={catalogKey(item)} value={catalogKey(item)}>{catalogLabel(item)}</option>)}
    </Select>}</Field>}
    {queue.isPending ? <Spinner /> : queue.isError ? <Notice tone="bad">{describeError(queue.error)}</Notice> :
      !queue.data.groups.length ? <p>{t('mediathek.noSimilar')}</p> : <div className="mt-4 space-y-3">
        {queue.data.groups.map(group => <Card key={titleId(group.members[0]!)} className="grid gap-1">
          {group.members.map(row => <Checkbox key={titleId(row)} label={<span className="break-all">{nameOf(row)} · {appLabel(row)}</span>}
            checked={selected.has(titleId(row))} onCheckedChange={checked => setPicked(current => checked ? [...current, row] : current.filter(item => titleId(item) !== titleId(row)))} />)}
        </Card>)}
      </div>}
  </Dialog>;
}
