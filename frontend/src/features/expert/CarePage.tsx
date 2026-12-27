import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Navigate, useLocation, useSearchParams } from 'react-router';
import { Card, Grid, PageHead, Row, Rows, TextLink } from '@/components/ui/blocks';
import { Field, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { CatalogCleanup } from '@/features/catalog/CatalogCleanup';
import { catalogLabel } from '@/features/catalog/catalogLabels';
import type { Catalog } from '@/features/catalog/CatalogPage';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';

const keyOf = (catalog: Catalog) => `${catalog.catalog_id}@${catalog.version}`;

/** Looking after a title catalog: where work waits, and a cleanup that deletes only after a preview. */
export default function CarePage() {
  const [params] = useSearchParams();
  const { state } = useLocation();
  const catalogs = useQuery({ queryKey: ['managed-catalogs'], staleTime: 30_000, queryFn: () => api<Catalog[]>('catalogs') });
  const [chosen, setChosen] = useState('');
  // Saved links with filters open the full table.
  if (params.size) return <Navigate to={`/catalog-care/all?${params}`} state={state} replace />;
  const catalog = catalogs.data?.find(item => keyOf(item) === chosen) ?? catalogs.data?.[0];
  const view = (name: string) => `/catalog-care/all?${new URLSearchParams(catalog ? { catalog: keyOf(catalog), view: name } : { view: name })}`;
  return <>
    <PageHead title={t('alpha10.catalog.navigation')} sub={t('ux.care.sub')} />
    {catalogs.isError && <Notice tone="bad">{describeError(catalogs.error)}</Notice>}
    {catalogs.isPending ? <Spinner /> : <Grid>
      <Rows className="self-start">
        {['open', 'unassigned', 'masters', 'hidden'].map(name => <Row key={name} title={t(`ux.care.view.${name}`)} sub={t(`ux.care.view.${name}.sub`)} to={view(name)} />)}
      </Rows>
      <Card>
        {catalog ? <>
          <Field label={t('ux.care.area')}>{props => <Select {...props} value={keyOf(catalog)} onChange={event => setChosen(event.target.value)}>
            {catalogs.data!.map(item => <option key={keyOf(item)} value={keyOf(item)}>{catalogLabel(item)}</option>)}
          </Select>}</Field>
          <p className="ux-small mt-3">{t('ux.care.help')}</p>
          <div className="ux-actions mt-4">
            <CatalogCleanup key={`empty-${keyOf(catalog)}`} catalog={catalog} empty label={t('ux.care.empty')} />
            <CatalogCleanup key={keyOf(catalog)} catalog={catalog} label={t('ux.care.check')} primary />
          </div>
        </> : <p>{t('ux.care.noCatalog')}</p>}
      </Card>
    </Grid>}
    <p className="mt-4"><TextLink to="/catalog-care/all">{t('ux.settings.details')}</TextLink></p>
    <Rows className="mt-4">
      <Row title={t('mediathek.title')} to="/mediathek" />
      <Row title={t('mediathek.expertTitles')} to="/catalog-care/titles" />
      <Row title={t('ux.catalog.lists')} to="/catalog-care/titles/lists" />
      <Row title={t('nav.catalogsAndLists')} to="/catalog-care/catalogs" />
    </Rows>
  </>;
}
