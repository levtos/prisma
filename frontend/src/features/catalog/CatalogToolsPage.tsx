import { useQuery } from '@tanstack/react-query';
import { useLocation } from 'react-router';
import { Notice, PageHeader, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';
import { useActiveRevision, useInfo } from '@/lib/queries';
import { CatalogClasses } from './CatalogClasses';
import type { Catalog } from './CatalogPage';
import { TitleSync } from './TitleSync';

export default function CatalogToolsPage() {
  const titleSync = useLocation().pathname.endsWith('/title-sync');
  const active = useActiveRevision();
  const info = useInfo();
  const catalogs = useQuery({ queryKey: ['managed-catalogs'], staleTime: 30_000, queryFn: () => api<Catalog[]>('catalogs') });
  if (titleSync) return <>
    <TitleSync page catalogs={catalogs.data ?? []} />
    {catalogs.isPending && <Spinner />}
    {catalogs.isError && <Notice tone="bad">{describeError(catalogs.error)}</Notice>}
  </>;
  if (info.data?.object_storage === true && !catalogs.isPending) return <>
    <CatalogClasses page config={active.data?.config} revision={active.data?.revision ?? 0} catalogs={catalogs.data ?? []} />
    {catalogs.isError && <Notice tone="bad">{describeError(catalogs.error)}</Notice>}
  </>;
  return <><PageHeader title={t('b39.nav.classes')} description={t('b39.classes.description')} />
    {(info.isPending || catalogs.isPending) && <Spinner />}
    {info.isError && <Notice tone="bad">{describeError(info.error)}</Notice>}
  </>;
}
