import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { Actions, BackLink, ButtonLink, Card, PageHead, Row, Rows, SearchField } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';
import type { Entry } from '../CatalogPage';
import { catalogValue } from '../catalogLabels';
import { titleLabel } from '../titleLabel';
import { CareConfirm } from './CareConfirm';
import { entryHref } from './CatalogHome';
import { catalogsHref } from './EntryPage';
import { careBody, dimensions, effectiveText, useCare, type CarePage } from './data';
import { useEntry } from './useEntry';

/** "Haupteintrag wählen": the variant takes over the class of the chosen entry. */
export default function MasterPage() {
  const { catalog, entry, read, loading, error } = useEntry();
  const navigate = useNavigate();
  const care = useCare();
  const [q, setQ] = useState('');
  const masters = useQuery({
    queryKey: ['catalog-masters', catalog?.catalog_id, catalog?.version, entry?.scope, entry?.media_type, entry?.signal_type, q],
    enabled: !!catalog && !!entry,
    queryFn: () => api<CarePage>(`catalogs/entries?${new URLSearchParams({ catalog_id: catalog!.catalog_id, definition_version: String(catalog!.version), view: 'masters', q, scope: entry!.scope, media_type: entry!.media_type, signal_type: entry!.signal_type })}`),
  });
  if (loading) return <><BackLink to="/catalog-care/titles">{t('ux.sources.tab.catalogs')}</BackLink><Spinner /></>;
  if (!catalog || !entry || !read) return <><BackLink to={catalogsHref(catalog)}>{t('ux.sources.tab.catalogs')}</BackLink><PageHead title={t('ux.catalog.gone')} sub={error ? describeError(error) : t('ux.catalog.gone.text')} /></>;
  const back = entryHref(catalog, entry.identity);
  const choices = (masters.data?.items ?? []).filter(row => row.identity !== entry.identity && row.scope === entry.scope && row.media_type === entry.media_type && row.signal_type === entry.signal_type);
  const current = (row: Entry) => !!entry.master_key && row.key === entry.master_key;
  const group = (master: Entry) => void care.check(careBody(catalog, read.content_revision, read.active_revision, 'group', [master.identity, entry.identity], { master: master.identity }));
  const keep = () => void care.check(careBody(catalog, read.content_revision, read.active_revision, entry.master_key ? 'ungroup' : 'standalone_review', [entry.identity],
    entry.master_key && !dimensions(catalog).length ? { classification: read.effective_classification } : {}));
  return <>
    <BackLink to={back}>{titleLabel(entry)}</BackLink>
    <PageHead title={t('ux.catalog.master.title')} sub={t('ux.catalog.master.sub', { name: titleLabel(entry) })} />
    <SearchField label={t('ux.catalog.master.search')} value={q} onChange={event => setQ(event.target.value)} className="mb-3" />
    {masters.isPending ? <Spinner /> : masters.isError ? <Notice tone="bad">{describeError(masters.error)}</Notice> : !choices.length ? <Card><p>{t('ux.catalog.nothing')}</p></Card>
      : <Rows>{choices.map(row => <Row key={row.identity} title={titleLabel(row)}
        sub={`${row.display_metadata?.artist || catalogValue('scope', row.scope)} · ${current(row) ? t('ux.catalog.master.current') : t('ux.catalog.master.becomes', { name: effectiveText(catalog, row) })}`}
        onClick={current(row) ? () => void navigate(back) : () => group(row)} />)}</Rows>}
    <Actions className="mt-5">
      <ButtonLink to={back}>{t('ux.catalog.skip')}</ButtonLink>
      <Button onClick={keep}>{t('ux.catalog.keepIndependent')}</Button>
    </Actions>
    <CareConfirm care={care} onSaved={() => void navigate(back)} />
  </>;
}
