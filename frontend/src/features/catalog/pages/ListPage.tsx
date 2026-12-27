import { useState } from 'react';
import { useSearchParams } from 'react-router';
import { Actions, BackLink, Card, Grid, PageHead, Row, Rows } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/dialog';
import { Field, Input, Select } from '@/components/ui/form';
import { Spinner } from '@/components/ui/layout';
import { ReadOnlyNotice } from '@/features/authoring/DraftBar';
import { DraftEditor } from '@/features/authoring/DraftEditor';
import { contractHref, definitionHref } from '@/features/authoring/ObjectReadLinks';
import { asArray, asObject, str, uniqueName } from '@/features/authoring/model';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { t } from '@/i18n';
import { clone, deepEqual, isObject, setAt, type Json, type JsonObject } from '@/lib/json';
import type { Registry } from '@/lib/types';
import { catalogUsage, catalogVersionName } from '../catalogVersioning';

export type ListKind = 'lists' | 'classes';
const ORDINAL = ['ux.catalog.list.first', 'ux.catalog.list.second', 'ux.catalog.list.third'];
const nameOf = (catalog: JsonObject) => str(catalog.display_name) || str(catalog.catalog_id);
const keyOf = (catalog: JsonObject) => `${str(catalog.catalog_id)}@${Number(catalog.version ?? 1)}`;
const collectionHref = (catalog?: JsonObject) => catalog ? `/catalog-care/catalogs?${new URLSearchParams({ catalog_id: str(catalog.catalog_id), version: String(catalog.version ?? 1) })}` : '/catalog-care/catalogs?new=1';

/** "Wertelisten" (stored value maps) and "Klassen verwalten" (classes of a catalog) share one shape. */
export default function ListPage({ kind }: { kind: ListKind }) {
  const source = useAuthoringSource();
  const [params, setParams] = useSearchParams();
  const config = source.config;
  const all = asArray(config?.catalogs).filter(isObject);
  const mine = all.filter(item => (item.kind === 'managed') === (kind === 'classes') && item.lifecycle !== 'retired');
  const wanted = params.get('catalog') ?? params.get('list');
  const current = mine.find(item => keyOf(item) === wanted) ?? mine[0];
  const back = <BackLink to="/catalog-care/titles">{t('ux.sources.tab.catalogs')}</BackLink>;
  const head = <PageHead title={t(`ux.catalog.${kind}.title`)} sub={t(`ux.catalog.${kind}.sub`)} />;
  if (source.loading) return <>{back}{head}<Spinner /></>;
  return <>
    {back}
    {head}
    <ReadOnlyNotice what={t('ux.catalog.lists')} />
    {!current || !config ? <Grid><Card><p>{t(`ux.catalog.${kind}.none`)}</p></Card><Rows><Row title={t('ux.catalog.list.new')} to={collectionHref()} /></Rows></Grid> : <>
      {mine.length > 1 && <Field label={t('ux.catalog.which')}>{props => <Select {...props} className="mb-2.5" value={keyOf(current)} onChange={event => setParams({ list: event.target.value }, { replace: true })}>
        {mine.map(item => <option key={keyOf(item)} value={keyOf(item)}>{nameOf(item)}</option>)}
      </Select>}</Field>}
      <ListForm key={keyOf(current)} kind={kind} config={config} catalog={current} index={asArray(config.catalogs).indexOf(current)} />
    </>}
  </>;
}

interface Change { config: Registry; title: string; summary: string }

function ListForm({ kind, config, catalog, index }: { kind: ListKind; config: Registry; catalog: JsonObject; index: number }) {
  const [draft, setDraft] = useState(() => clone(catalog));
  const [change, setChange] = useState<Change | null>(null);
  const [removing, setRemoving] = useState(false);
  const usage = catalogUsage(config, str(catalog.catalog_id), Number(catalog.version ?? 1));
  const used = usage.definitions.length + usage.direct.length + usage.indirect.length > 0;
  const schema = asObject(draft.classification_schema);
  const legend = asObject(schema.legend);
  const entries = asObject(draft.entries);
  const fields = kind === 'classes'
    ? asArray(schema.values).map(str).map((value, position) => ({ id: value, label: ORDINAL[position] ? t(ORDINAL[position]!) : t('ux.catalog.list.nth', { count: position + 1 }), value: str(asObject(legend[value]).display_name) || value, locked: false }))
    : Object.entries(entries).map(([key, value]) => ({ id: key, label: t('ux.catalog.list.meaning', { key }), value: typeof value === 'string' ? value : JSON.stringify(value), locked: typeof value !== 'string' }));
  const write = (id: string, text: string) => setDraft(current => kind === 'classes'
    ? { ...current, classification_schema: { ...asObject(current.classification_schema), legend: { ...asObject(asObject(current.classification_schema).legend), [id]: { description: '', ...asObject(asObject(asObject(current.classification_schema).legend)[id]), display_name: text } } } }
    : { ...current, entries: { ...asObject(current.entries), [id]: text } });
  const changed = !deepEqual(draft, catalog);
  const check = () => setChange({ config: setAt(config, `/catalogs/${index}`, draft) as Registry, title: t(`ux.catalog.${kind}.title`), summary: t('ux.sources.checkSummary', { name: nameOf(draft) }) });
  const copy = () => {
    const next = { ...clone(draft), catalog_id: uniqueName(`${str(catalog.catalog_id)}_kopie`, asArray(config.catalogs).filter(isObject).map(item => str(item.catalog_id))), display_name: t('ux.sources.copyOf', { name: nameOf(draft) }), version: 1 };
    setChange({ config: { ...config, catalogs: [...asArray(config.catalogs), next] as Json } as Registry, title: t('ux.sources.copy'), summary: t('ux.sources.copySummary', { name: str(next.display_name) }) });
  };
  const remove = () => {
    setRemoving(false);
    setChange({ config: { ...config, catalogs: asArray(config.catalogs).filter((_, position) => position !== index) } as Registry, title: t('ux.sources.remove'), summary: t('ux.sources.removeSummary', { name: nameOf(catalog) }) });
  };
  const nameOfDefinition = (row: JsonObject) => str(row.display_name) || str(row.type_id);
  return <>
    <Grid>
      <Card className="space-y-3">
        <Field label={t('ux.sources.name')}>{props => <Input {...props} maxLength={128} value={str(draft.display_name)} placeholder={str(catalog.catalog_id)} onChange={event => setDraft(current => ({ ...current, display_name: event.target.value }))} />}</Field>
        {fields.map(field => <Field key={field.id} label={field.label}>{props => <Input {...props} disabled={field.locked} maxLength={128} value={field.value} onChange={event => write(field.id, event.target.value)} />}</Field>)}
        <Actions>
          <Button onClick={copy}>{t('ux.catalog.list.copy')}</Button>
          <Button disabled={used} disabledReason={t('ux.catalog.list.used')} onClick={() => setRemoving(true)}>{t('ux.sources.remove')}</Button>
          <Button variant="primary" disabled={!changed} disabledReason={t('ux.sources.unchanged')} onClick={check}>{t('ux.manual.check')}</Button>
        </Actions>
      </Card>
      <Rows>
        {!used && <div className="ux-row"><span className="ux-row-main">{t('ux.catalog.list.unused')}</span></div>}
        {usage.definitions.map(row => <Row key={`${str(row.type_id)}@${Number(row.type_version)}`} title={t('ux.catalog.list.template', { name: nameOfDefinition(row) })} to={definitionHref(str(row.type_id), Number(row.type_version))} />)}
        {usage.direct.map(id => <Row key={id} title={t('ux.catalog.list.contract', { name: catalogVersionName(config, id) })} to={contractHref(id)} />)}
        {usage.indirect.map(id => <Row key={id} title={t('ux.catalog.list.indirect', { name: catalogVersionName(config, id) })} to={contractHref(id)} />)}
        <Row title={t('ux.catalog.list.newVersion')} to={collectionHref(catalog)} />
        <Row title={t('ux.sources.allSettings')} to={collectionHref(catalog)} />
      </Rows>
    </Grid>
    <ConfirmDialog open={removing} onOpenChange={setRemoving} title={t('ux.sources.remove.ask')} description={t('ux.sources.remove.unused')} confirmLabel={t('ux.sources.remove.confirm')} onConfirm={remove} />
    {change && <DraftEditor base={config} input={change.config} dirty={!deepEqual(change.config, config)} title={change.title}
      plan={() => ({ config: change.config })} onClose={() => setChange(null)} onSaved={() => setChange(null)}>
      <p>{change.summary}</p>
    </DraftEditor>}
  </>;
}
