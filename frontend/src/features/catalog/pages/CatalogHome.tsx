import { useState } from 'react';
import { Navigate, useLocation } from 'react-router';
import { Actions, ButtonLink, Card, Grid, Row, Rows, SearchField, Section } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { SourcesHead } from '@/features/sources/pages/SourcesHead';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { daysAgo } from '@/lib/when';
import { catalogLabel } from '../catalogLabels';
import { titleLabel } from '../titleLabel';
import type { Catalog, Entry } from '../CatalogPage';
import { catalogKey, effectiveText, useCatalog, useEntries } from './data';

export const entryHref = (catalog: Catalog, identity: string, page = 'entry') => `/sources/catalogs/${page}?${new URLSearchParams({ catalog: catalogKey(catalog), identity })}`;

/** "Noch offen · Standard „Ruhig“" or "Variante · vorgestern gesehen". */
function entryLine(catalog: Catalog, entry: Entry): string {
  const days = entry.last_seen ? daysAgo(entry.last_seen, Date.now()) : null;
  const seen = days === null ? '' : days <= 0 ? t('ux.catalog.seen.today') : days === 1 ? t('ux.catalog.seen.yesterday') : t('ux.catalog.seen.days', { count: days });
  const parts = entry.master_key ? [t('ux.catalog.variant'), seen]
    : entry.review_status === 'open' ? [t('ux.catalog.open'), t('ux.catalog.standard', { name: effectiveText(catalog, entry) })]
    : [t('ux.catalog.class', { name: effectiveText(catalog, entry) }), seen];
  return parts.filter(Boolean).join(' · ');
}

function Entries({ catalog, q, view }: { catalog: Catalog; q: string; view: string }) {
  const [after, setAfter] = useState('');
  const entries = useEntries(catalog, { q, view, after });
  if (entries.isPending) return <Spinner />;
  if (entries.isError) return <Notice tone="bad">{describeError(entries.error)}</Notice>;
  if (!entries.data.items.length) return <Card><p>{t(q ? 'ux.catalog.nothing' : view === 'open' ? 'ux.catalog.noneOpen' : 'ux.catalog.empty')}</p></Card>;
  return <>
    <Rows>{entries.data.items.map(entry => <Row key={entry.identity} title={titleLabel(entry)} sub={entryLine(catalog, entry)} to={entryHref(catalog, entry.identity)} />)}</Rows>
    {(after || entries.data.next_cursor) && <Actions className="mt-2.5">
      {after && <Button onClick={() => setAfter('')}>{t('alpha10.catalog.first')}</Button>}
      {entries.data.next_cursor && <Button onClick={() => setAfter(entries.data.next_cursor!)}>{t('alpha10.catalog.next')}</Button>}
    </Actions>}
  </>;
}

/** Saved links to the full value-list collection keep working. */
const COLLECTION_QUERY = ['tab', 'catalog_id', 'item', 'new', 'add'];

export default function CatalogHome() {
  const location = useLocation();
  const { catalog, catalogs, params, choose } = useCatalog();
  const [q, setQ] = useState('');
  const [onlyOpen, setOnlyOpen] = useState(false);
  const open = useEntries(catalog, { view: 'open' });
  if (COLLECTION_QUERY.some(key => params.has(key))) return <Navigate replace to={`/sources/catalogs/all${location.search}`} state={location.state} />;
  const count = open.data ? `${open.data.items.length}${open.data.next_cursor ? '+' : ''}` : '';
  const query = catalog ? `?${new URLSearchParams({ catalog: catalogKey(catalog) })}` : '';
  return <>
    <SourcesHead current="catalogs" />
    {catalog && <SearchField label={t('ux.catalog.search')} value={q} onChange={event => setQ(event.target.value)} className="mb-3" />}
    <Actions className="mb-5">
      {catalog && <Button aria-pressed={onlyOpen} onClick={() => setOnlyOpen(!onlyOpen)}>{count ? t('ux.catalog.openCount', { count }) : t('ux.catalog.openOnly')}</Button>}
      {catalog && <ButtonLink to={`/sources/catalogs/group${query}`}>{t('ux.catalog.together')}</ButtonLink>}
      <ButtonLink to="/sources/catalogs/lists">{t('ux.catalog.lists')}</ButtonLink>
    </Actions>
    {catalogs.isPending ? <Spinner /> : catalogs.isError ? <Notice tone="bad">{describeError(catalogs.error)}</Notice> : !catalog ? <Card><p>{t('ux.catalog.none')}</p></Card> : <Grid>
      <Section title={catalogLabel(catalog)}>
        {catalogs.data.length > 1 && <Field label={t('ux.catalog.which')}>{props => <Select {...props} className="mb-2.5" value={catalogKey(catalog)} onChange={event => choose(event.target.value)}>
          {catalogs.data.map(item => <option key={catalogKey(item)} value={catalogKey(item)}>{catalogLabel(item)}</option>)}
        </Select>}</Field>}
        <Entries key={`${catalogKey(catalog)} ${q} ${onlyOpen}`} catalog={catalog} q={q} view={onlyOpen ? 'open' : 'all'} />
      </Section>
      <Section title={t('ux.catalog.change')}>
        <Rows>
          <Row title={t('ux.catalog.classes')} to={`/sources/catalogs/classes${query}`} />
          <Row title={t('ux.catalog.history')} to={`/sources/catalogs/history${query}`} />
          <Row title={t('ux.catalog.inspect')} to="/catalog-care" />
        </Rows>
      </Section>
    </Grid>}
  </>;
}
