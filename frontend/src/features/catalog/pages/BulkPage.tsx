import { useState } from 'react';
import { useLocation } from 'react-router';
import { Actions, BackLink, Card, Grid, PageHead, Row, Rows, SearchField } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/controls';
import { Field, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { useActiveRevision } from '@/lib/queries';
import type { Catalog, Entry } from '../CatalogPage';
import { ClassField, classLabel, type ClassValue } from '../ClassFields';
import { titleLabel } from '../titleLabel';
import { catalogsHref } from './EntryPage';
import { careBody, classWord, dimensions, effectiveText, useCare, useCatalog, useEntries } from './data';

/** "Gemeinsam ändern": only marked and visible entries change; variants follow their main entry. */
export default function BulkPage() {
  const { catalog, catalogs } = useCatalog();
  if (catalogs.isPending) return <Spinner />;
  if (!catalog) return <><BackLink to="/catalog-care/titles">{t('ux.sources.tab.catalogs')}</BackLink><PageHead title={t('ux.catalog.together')} sub={t('ux.catalog.none')} /></>;
  return <Bulk catalog={catalog} />;
}

function Bulk({ catalog }: { catalog: Catalog }) {
  const care = useCare();
  const active = useActiveRevision();
  const { search } = useLocation();
  const [q, setQ] = useState('');
  const [marked, setMarked] = useState<string[]>([]);
  const named = dimensions(catalog);
  const [value, setValue] = useState(catalog.classification_schema.values[0] ?? '');
  const [classKey, setClassKey] = useState(named[0]?.class_key ?? '');
  const [classValue, setClassValue] = useState<ClassValue | undefined>(undefined);
  const entries = useEntries(catalog, { q });
  const rows = entries.data?.items ?? [];
  const selected = rows.filter(row => marked.includes(row.identity));
  const definition = named.find(item => item.class_key === classKey);
  const roots = selected.filter(row => !row.master_key);
  const follows = (row: Entry) => !!row.master_key && roots.some(root => root.key === row.master_key && root.scope === row.scope);
  const affected = [...roots, ...selected.filter(follows)];
  const newName = definition ? classLabel(definition, classValue) : classWord(catalog, value);
  const check = () => void care.check(careBody(catalog, entries.data!.content_revision, active.data?.revision ?? 0, 'classify', roots.map(row => row.identity),
    named.length ? { class_key: classKey, ...(classValue === undefined ? {} : { class_value: classValue }) } : { classification: value }));

  if (care.checked) {
    const contracts = care.checked.impact.affected_contracts;
    return <>
      <BackLink to={{ search }} onClick={care.reset}>{t('ux.catalog.together')}</BackLink>
      <PageHead title={t(affected.length === 1 ? 'ux.catalog.bulk.one' : affected.length === 2 ? 'ux.catalog.bulk.two' : 'ux.catalog.bulk.many', { count: affected.length })} sub={t('ux.catalog.bulk.unsaved')} />
      {care.error && <Notice tone="bad">{care.error}</Notice>}
      <Grid>
        <Rows>{affected.map(row => <Row key={row.identity} title={titleLabel(row)} sub={row.master_key ? t('ux.catalog.bulk.follows', { name: newName }) : t('ux.catalog.bulk.change', { from: effectiveText(catalog, row), to: newName })} />)}</Rows>
        <Card className="space-y-3">
          <h2 className="ux-h2">{t('ux.catalog.bulk.users')}</h2>
          <p>{contracts ? t('ux.catalog.bulk.contracts', { count: contracts }) : t('ux.catalog.bulk.noContracts')}</p>
          <Actions>
            <Button onClick={care.reset}>{t('common.cancel')}</Button>
            <Button variant="primary" disabled={care.busy} disabledReason={t('alpha7.copy.inProgress')} onClick={() => void care.save().then(done => { if (done) setMarked([]); })}>{t(affected.length === 2 ? 'ux.catalog.bulk.saveBoth' : affected.length === 1 ? 'ux.catalog.save.confirm' : 'ux.catalog.bulk.save', { count: affected.length })}</Button>
          </Actions>
        </Card>
      </Grid>
    </>;
  }
  return <>
    <BackLink to={catalogsHref(catalog)}>{t('ux.sources.tab.catalogs')}</BackLink>
    <PageHead title={t('ux.catalog.together')} sub={t('ux.catalog.bulk.sub')} />
    {care.saved && <Notice tone="ok">{t('a2.edit.catalogSaved')}</Notice>}
    {care.error && <Notice tone="bad">{care.error}</Notice>}
    <SearchField label={t('ux.catalog.search')} value={q} onChange={event => { setQ(event.target.value); setMarked([]); }} className="mb-3" />
    {entries.isPending ? <Spinner /> : entries.isError ? <Notice tone="bad">{describeError(entries.error)}</Notice> : <Card className="space-y-3">
      {!rows.length && <p>{t('ux.catalog.nothing')}</p>}
      <div className="flex flex-col items-start gap-2">{rows.map(row => <Checkbox key={row.identity} label={titleLabel(row)} checked={marked.includes(row.identity)}
        onCheckedChange={on => setMarked(current => on === true ? [...current, row.identity] : current.filter(identity => identity !== row.identity))} />)}</div>
      {named.length > 1 && <Field label={t('ux.catalog.bulk.which')}>{props => <Select {...props} value={classKey} onChange={event => { setClassKey(event.target.value); setClassValue(undefined); }}>
        {named.map(item => <option key={item.class_key} value={item.class_key}>{item.display_name}</option>)}
      </Select>}</Field>}
      {definition ? <ClassField definition={definition} value={classValue} emptyLabel={t('ux.catalog.noClass')} onChange={setClassValue} />
        : <Field label={t('ux.catalog.bulk.newClass')}>{props => <Select {...props} value={value} onChange={event => setValue(event.target.value)}>
          {catalog.classification_schema.values.map(item => <option key={item} value={item}>{classWord(catalog, item)}</option>)}
        </Select>}</Field>}
      {selected.some(row => row.master_key) && <p className="ux-small">{t(selected.some(row => row.master_key && !follows(row)) ? 'ux.catalog.bulk.variantAlone' : 'ux.catalog.bulk.variantFollows')}</p>}
      <Actions><Button variant="primary" disabled={!roots.length || care.busy} disabledReason={t('ux.catalog.bulk.pick')} onClick={check}>{t(affected.length === 1 ? 'ux.catalog.bulk.checkOne' : 'ux.catalog.bulk.check', { count: affected.length })}</Button></Actions>
    </Card>}
  </>;
}
