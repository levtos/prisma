import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Actions, BackLink, Card, Grid, PageHead, Row, Rows } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';
import { daysAgo } from '@/lib/when';
import type { Catalog } from '../CatalogPage';
import { catalogLabel } from '../catalogLabels';
import { catalogsHref } from './EntryPage';
import { catalogKey, useCatalog } from './data';

const dayAndMonth = new Intl.DateTimeFormat('de-DE', { timeZone: 'Europe/Berlin', day: 'numeric', month: 'long' });
interface State { revision: number; head_revision: number; at: string; reason: string; affected: string[] }

const dayLabel = (at: string) => daysAgo(at, Date.now()) === 0 ? t('ux.catalog.today') : dayAndMonth.format(Date.parse(at));
const older = (catalog: Catalog, view: string) => `/catalog-care?${new URLSearchParams({ catalog: catalogKey(catalog), view })}`;

/** "Katalog · Änderungen": choose a stored state first; restoring keeps its own check. */
export default function HistoryPage() {
  const { catalog, catalogs, choose } = useCatalog();
  const [after, setAfter] = useState('');
  const history = useQuery({
    queryKey: ['catalog-history', 'simple', catalog?.catalog_id, catalog?.version, after], enabled: !!catalog,
    queryFn: () => api<State[]>(`catalogs/history?${new URLSearchParams({ catalog_id: catalog!.catalog_id, definition_version: String(catalog!.version), after })}`),
  });
  const list = catalog ? `/catalog-care/catalogs?${new URLSearchParams({ catalog_id: catalog.catalog_id, version: String(catalog.version) })}` : '/catalog-care/catalogs';
  return <>
    <BackLink to={catalogsHref(catalog)}>{t('ux.sources.tab.catalogs')}</BackLink>
    <PageHead title={t('ux.catalog.history.title')} sub={t('ux.catalog.history.sub')} />
    {catalogs.isPending ? <Spinner /> : !catalog ? <Card><p>{t('ux.catalog.none')}</p></Card> : <>
      {catalogs.data!.length > 1 && <Field label={t('ux.catalog.which')}>{props => <Select {...props} className="mb-2.5" value={catalogKey(catalog)} onChange={event => { choose(event.target.value); setAfter(''); }}>
        {catalogs.data!.map(item => <option key={catalogKey(item)} value={catalogKey(item)}>{catalogLabel(item)}</option>)}
      </Select>}</Field>}
      <Grid>
        <div>
          {history.isPending ? <Spinner /> : history.isError ? <Notice tone="bad">{describeError(history.error)}</Notice> : !history.data.length ? <Card><p>{t('ux.catalog.history.none')}</p></Card>
            : <Rows>{history.data.map(state => <Row key={state.revision} to={older(catalog, 'history')}
              title={state.revision === state.head_revision ? t('ux.catalog.history.active', { day: dayLabel(state.at) }) : dayLabel(state.at)}
              sub={t(state.affected.length === 1 ? 'ux.catalog.history.one' : 'ux.catalog.history.many', { count: state.affected.length })} />)}</Rows>}
          {(after || history.data?.length === 100) && <Actions className="mt-2.5">
            {after && <Button onClick={() => setAfter('')}>{t('alpha10.catalog.first')}</Button>}
            {history.data?.length === 100 && <Button onClick={() => setAfter(String(history.data!.at(-1)!.revision))}>{t('alpha10.catalog.older')}</Button>}
          </Actions>}
        </div>
        <Rows>
          <Row title={t('ux.catalog.history.newVersion')} to={list} />
          <Row title={t('ux.catalog.history.users')} to={list} />
          <Row title={t('ux.catalog.history.older')} to={older(catalog, 'all')} />
        </Rows>
      </Grid>
    </>}
  </>;
}
