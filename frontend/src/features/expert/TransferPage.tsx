import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { ButtonLink, Card, Grid, PageHead, Row, Rows } from '@/components/ui/blocks';
import { Field, Select } from '@/components/ui/form';
import { Notice } from '@/components/ui/layout';
import type { Catalog } from '@/features/catalog/CatalogPage';
import { TitleSync } from '@/features/catalog/TitleSync';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';

/** Taking entries over is always checked first; the preview dialog is the one that saves. */
export default function TransferPage() {
  const [task, setTask] = useState('titles');
  const catalogs = useQuery({ queryKey: ['managed-catalogs'], staleTime: 30_000, queryFn: () => api<Catalog[]>('catalogs') });
  return <>
    <PageHead title={t('ux.transfer.title')} sub={t('ux.transfer.sub')} />
    {catalogs.isError && <Notice tone="bad">{describeError(catalogs.error)}</Notice>}
    <Grid>
      <Card>
        <Field label={t('ux.transfer.task')}>{props => <Select {...props} value={task} onChange={event => setTask(event.target.value)}>
          {['titles', 'classes'].map(value => <option key={value} value={value}>{t(`ux.transfer.task.${value}`)}</option>)}
        </Select>}</Field>
        <p className="mt-3">{t(`ux.transfer.effect.${task}`)}</p>
        <div className="ux-actions mt-4">
          {task === 'titles'
            ? <TitleSync catalogs={catalogs.data ?? []} label={t('ux.transfer.check')} />
            : <ButtonLink primary to="/catalog-care/classes">{t('ux.transfer.check')}</ButtonLink>}
        </div>
      </Card>
      <Rows className="self-start">
        {(catalogs.data ?? []).map(catalog => <Row key={`${catalog.catalog_id}@${catalog.version}`} title={catalog.display_name || catalog.catalog_id} sub={t('ux.transfer.catalog')}
          to={`/catalog-care/all?${new URLSearchParams({ catalog: `${catalog.catalog_id}@${catalog.version}` })}`} />)}
        <Row title={t('b17.variantsCheck')} to="/catalog-care/all" />
        <Row title={t('b39.nav.classes')} to="/catalog-care/classes" />
      </Rows>
    </Grid>
  </>;
}
