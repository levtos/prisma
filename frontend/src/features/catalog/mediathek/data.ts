import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { t } from '@/i18n';
import { api } from '@/lib/api';
import type { Catalog, Entry } from '../CatalogPage';
import { catalogLabel, catalogValue } from '../catalogLabels';
import type { ClassValue } from '../ClassFields';
import { catalogKey } from '../pages/data';
import { titleKeyParts } from '../titleLabel';

export const kinds = ['movie', 'series', 'music', 'music_video', 'radio', 'game', 'youtube_video', 'live_tv', 'trailer', 'bonus', 'adult', 'other', 'unknown'] as const;
export type Kind = typeof kinds[number];
export type Origin = 'explicit' | 'inherited' | 'app' | 'device' | 'default' | 'source' | 'unknown';
export type Values = Record<string, ClassValue>;
export type LibraryCatalog = Catalog & {
  lifecycle?: string;
  scope_defaults?: Record<string, { device?: Values; apps?: Record<string, Values> }>;
};
export type Title = Omit<Entry, 'class_origins' | 'catalog_metadata'> & {
  class_origins?: Record<string, Origin>;
  catalog_metadata?: Entry['catalog_metadata'] & { media_series_title?: string; media_season?: number; media_episode?: number };
  media_kind?: Kind;
  media_kind_origin?: Origin;
  media_kind_override?: Kind;
  unavailable_class_values?: Values;
  reviewed_at?: string;
  /** The app column: a person's choice, the reported app or the music path. */
  shown_app_id?: string;
  shown_app_name?: string;
  app_override?: AppChoice;
};
export interface AppChoice { app_id: string; app_name: string }
export interface Sightings { first_seen?: string; last_seen?: string; seen_count?: number }
export interface EditorRead {
  entry: Title | null;
  row_version?: number | null;
  effective_classification: string;
  effective_class_values?: Values;
  class_origins?: Record<string, Origin>;
  unavailable_class_values?: Values;
  media_kind?: Kind;
  media_kind_origin?: Origin;
  master?: string | null;
  master_title?: string | null;
  sightings?: Sightings;
  source_name?: string;
}
export interface ScopeCount {
  catalog_id: string;
  definition_version: number;
  scope: string;
  app: string | null;
  app_name: string | null;
  count: number;
}
export interface LibraryPage {
  items: Title[];
  next_cursor: string | null;
  previous_cursor?: string | null;
  /** Position and size of this page within `total`. */
  offset?: number;
  limit?: number;
  total?: number;
  matching_entries?: number;
  title_counts?: Record<Kind, number>;
  title_scopes?: ScopeCount[];
  app_labels?: Record<string, string | null>;
  filter_values?: Record<string, string[]>;
}
export type Filters = Record<string, string>;
export const owners = (catalogs: LibraryCatalog[]) => new Map(catalogs.map(catalog => [catalogKey(catalog), catalog]));
export const titleOwner = (row: Pick<Title, 'catalog_id' | 'definition_version'>) => `${row.catalog_id}@${row.definition_version}`;
export const titleId = (row: Title) => `${titleOwner(row)}:${row.identity}`;
/** A kind a newer server knows and this page does not reads as "unknown". */
export const kindLabel = (kind?: Kind) => t(`mediathek.kind.${kind && kinds.includes(kind) ? kind : 'unknown'}`);
export const originLabel = (origin?: Origin) => t(`mediathek.origin.${origin ?? 'unknown'}`);
export const nameOf = (row: Title) => row.display_name || row.display_metadata?.title || titleKeyParts(row.key)?.title || row.key;
export const artistOf = (row: Title) => row.display_metadata?.artist ?? titleKeyParts(row.key)?.artist ?? '';
export const appLabel = (row: Title) => row.shown_app_name || row.catalog_metadata?.app_name || t('mediathek.noApp');
/** A typed name that fits a known app means that app; any other name is its own. */
export function appChoice(name: string, known: Record<string, string | null> | undefined): AppChoice | null {
  const wanted = name.trim();
  if (!wanted) return null;
  const match = Object.entries(known ?? {}).find(([, label]) => label?.toLocaleLowerCase('de') === wanted.toLocaleLowerCase('de'));
  return match ? { app_id: match[0], app_name: match[1]! } : { app_id: `manual:${wanted.toLocaleLowerCase('de')}`, app_name: wanted };
}
/** An empty field removes the own number; the reported one then counts again. */
export const episodeNumber = (text: string) => /^\d{1,5}$/.test(text.trim()) ? Number(text) : null;
export const deviceLabel = (scope: string, catalog?: LibraryCatalog) => {
  const name = catalogValue('scope', scope);
  return name === catalogValue('scope', '') && catalog ? catalogLabel(catalog) : name;
};
export const titleLink = (row: Title) => `/mediathek/titel?${new URLSearchParams({ catalog: titleOwner(row), identity: row.identity })}`;
/** A title may sit under a main title of another kind; the server holds the same table. */
const KINDS_ABOVE: Partial<Record<Kind, Kind[]>> = {
  music_video: ['music'], trailer: ['movie', 'series'], bonus: ['movie', 'series'],
};
export const kindsAbove = (kind?: Kind): Kind[] => (kind && KINDS_ABOVE[kind]) || [];
export const compatibleParent = (child: Title, candidate: Title) => {
  // A music video or trailer often comes from another app than its song or film.
  const across = !!candidate.media_kind && kindsAbove(child.media_kind).includes(candidate.media_kind);
  return titleOwner(child) === titleOwner(candidate) && child.scope === candidate.scope &&
    child.media_type === candidate.media_type && child.signal_type === candidate.signal_type &&
    !candidate.master_identity && child.identity !== candidate.identity &&
    (across || !child.catalog_metadata?.app_id || !candidate.catalog_metadata?.app_id || child.catalog_metadata.app_id === candidate.catalog_metadata.app_id) &&
    (across || !child.media_kind || !candidate.media_kind || child.media_kind === 'unknown' || candidate.media_kind === 'unknown' || child.media_kind === candidate.media_kind);
};

export const catalogParams = (catalog?: LibraryCatalog) => ({
  catalog_id: catalog?.catalog_id ?? 'all',
  definition_version: String(catalog?.version ?? 1),
});

const titleParameters = (catalog: LibraryCatalog | undefined, filters: Filters) =>
  ({ ...catalogParams(catalog), grouped: 'true', signal_type: 'title', library: 'true', limit: '25', ...filters });
const readTitles = (parameters: Filters, signal?: AbortSignal) =>
  api<LibraryPage>(`catalogs/care?${new URLSearchParams(parameters)}`, { signal });

export function useTitles(catalog: LibraryCatalog | undefined, filters: Filters, enabled = true) {
  const parameters = titleParameters(catalog, filters);
  return useQuery({
    queryKey: ['catalog-entries', 'library', parameters],
    enabled,
    queryFn: ({ signal }) => readTitles(parameters, signal),
  });
}

/** Every title the filters find, over all pages; nested titles count on their own. */
export async function allMatches(catalog: LibraryCatalog | undefined, filters: Filters, signal?: AbortSignal) {
  const found: Title[] = [];
  let after = '';
  do {
    const page = await readTitles({ ...titleParameters(catalog, filters), grouped: 'false', limit: '250', after }, signal);
    found.push(...page.items.filter(row => row.matches_filter !== false));
    after = page.next_cursor ?? '';
  } while (after && !signal?.aborted);
  return found;
}

export const PAGE_SIZES = ['25', '50', '100', '250'];
const SIZE_KEY = 'prisma.mediathek.pageSize';
export function storedPageSize() {
  try {
    const value = localStorage.getItem(SIZE_KEY);
    return value && PAGE_SIZES.includes(value) ? value : PAGE_SIZES[0]!;
  } catch { return PAGE_SIZES[0]!; }
}
export function rememberPageSize(value: string) {
  try { localStorage.setItem(SIZE_KEY, value); } catch { /* The choice still holds on this page. */ }
}

export function useFamily(catalog: LibraryCatalog, identity: string, filters: Filters, enabled: boolean) {
  const parameters = { ...catalogParams(catalog), identity, limit: '100', ...filters };
  return useQuery({
    queryKey: ['catalog-detail', 'library', parameters],
    enabled,
    queryFn: ({ signal }) => api<{ entry: Title; variants: Title[]; next_cursor: string | null }>(`catalogs/care/detail?${new URLSearchParams(parameters)}`, { signal }),
  });
}

export const readTitle = (catalog: LibraryCatalog, identity: string, signal?: AbortSignal) =>
  api<EditorRead>(`catalogs/entry?${new URLSearchParams({ ...catalogParams(catalog), identity })}`, { signal });

/** One save takes at most this many titles; a larger selection is saved in parts. */
export const PART_SIZE = 500;
export type RowRead = { identity: string } & Pick<EditorRead, 'entry' | 'row_version'>;
export async function readRows(catalog: LibraryCatalog, identities: string[], signal?: AbortSignal) {
  const items: RowRead[] = [];
  for (let start = 0; start < identities.length; start += PART_SIZE) {
    const reply = await api<{ items: RowRead[] }>('catalogs/rows/read', {
      method: 'POST', signal,
      body: { catalog_id: catalog.catalog_id, definition_version: catalog.version, identities: identities.slice(start, start + PART_SIZE) },
    });
    items.push(...reply.items);
  }
  return items;
}

export function useSearchText(value: string) {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), 250);
    return () => clearTimeout(timer);
  }, [value]);
  return settled;
}

/** Preserve identity and unrelated stored overrides. Optional source metadata stays server-owned. */
export function rowChange(row: Title) {
  return {
    key: row.key,
    scope: row.scope,
    media_type: row.media_type,
    signal_type: row.signal_type,
    classification: row.classification ?? null,
    class_values: row.class_values ?? {},
    master_key: row.master_key ?? null,
    display_name: row.display_name ?? '',
    note: row.note ?? '',
    tombstone: row.tombstone ?? false,
  };
}
export type RowChange = ReturnType<typeof rowChange> & {
  media_kind_override?: Kind | null;
  app_override?: AppChoice | null;
  season_override?: number | null;
  episode_override?: number | null;
  deleted?: boolean;
  display_metadata?: { title?: string; artist?: string };
  reviewed_at?: string | null;
};
export interface DefaultChange { scope: string; app?: string; class_values: Values; expected_class_values: Values }
export interface RowsRequest {
  catalog_id: string;
  definition_version: number;
  reason: string;
  row_versions?: Record<string, number | null>;
  changes?: RowChange[];
  defaults?: DefaultChange[];
}
export const rowsRequest = (catalog: LibraryCatalog) => ({
  catalog_id: catalog.catalog_id, definition_version: catalog.version, reason: t('mediathek.reason'),
});
