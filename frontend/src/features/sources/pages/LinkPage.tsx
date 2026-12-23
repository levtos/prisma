import { useEffect, useState } from 'react';
import { useParams } from 'react-router';
import { Actions, BackLink, Card, Grid, PageHead, Row, Rows } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/dialog';
import { Field, Input, Select } from '@/components/ui/form';
import { Spinner } from '@/components/ui/layout';
import { DraftEditor } from '@/features/authoring/DraftEditor';
import { ReadOnlyNotice } from '@/features/authoring/DraftBar';
import { asArray, asObject, str, uniqueName } from '@/features/authoring/model';
import { OBJECT_COLLECTIONS, type ObjectKindName } from '@/features/authoring/objectSave';
import { contractHref, sourceHref } from '@/features/authoring/ObjectReadLinks';
import { sourcesUsingDependency } from '@/features/authoring/usage';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { hasTranslation, t } from '@/i18n';
import { codeLabel } from '@/i18n/codes';
import { clone, deepEqual, isObject, setAt, type Json, type JsonObject } from '@/lib/json';
import { useObjectStorage } from '@/lib/queries';
import type { Registry } from '@/lib/types';
import { useSources } from './useSources';

export type LinkKind = 'link' | 'needs' | 'edit';

interface Change { config: Registry; target?: { kind: ObjectKindName; id: string }; title: string; summary: string }

const dependencyName = (row: JsonObject) => str(row.display_name) || (hasTranslation(`ux.sources.dependency.${str(row.kind)}`) ? t(`ux.sources.dependency.${str(row.kind)}`) : codeLabel(row.kind));

/** "Offen oder zu", "Zahl in Grad" – what a source delivers, in words. */
export function answerKind(source: JsonObject): string {
  const schema = asObject(source.value_schema);
  const type = str(schema.type) || (source.source_type === 'numeric' ? 'number' : source.source_type === 'boolean' ? 'bool' : str(source.source_type));
  if (source.sensor_kind === 'contact') return t('ux.sources.answer.contact');
  if (type === 'bool') return t('ux.sources.answer.bool');
  if (type === 'number') return schema.unit ? t('ux.sources.answer.numberIn', { unit: str(schema.unit) }) : t('ux.sources.answer.number');
  if (type === 'enum') return t('ux.sources.answer.choice');
  return type === 'text' ? t('ux.sources.answer.text') : codeLabel(type);
}

/**
 * The link to the contract, the needed connection and the source itself share one
 * page shape: what is affected, then name and value, then copy, remove and check.
 */
export default function LinkPage({ kind }: { kind: LinkKind }) {
  const { sourceId = '' } = useParams();
  const src = useAuthoringSource();
  const rowsMode = useObjectStorage();
  const { items } = useSources();
  const item = items.find(entry => entry.id === sourceId);
  const config = src.config;
  const sources = asArray(config?.sources).filter(isObject);
  const bindings = asArray(config?.bindings).filter(isObject);
  const dependencies = asArray(config?.dependencies).filter(isObject);
  const sourceIndex = sources.findIndex(row => row.source_id === sourceId);
  const source = sources[sourceIndex];
  const bindingIndex = bindings.findIndex(row => row.source_id === sourceId);
  const binding = bindings[bindingIndex];
  const dependencyIndex = dependencies.findIndex(row => row.dependency_id === source?.dependency_id);
  const initialName = str(kind === 'link' ? binding?.display_name || source?.display_name : source?.display_name);
  const initialChoice = str(kind === 'link' ? binding?.source_id : source?.dependency_id);
  const [name, setName] = useState(initialName);
  const [choice, setChoice] = useState(initialChoice);
  const [change, setChange] = useState<Change | null>(null);
  const [removing, setRemoving] = useState(false);
  useEffect(() => { setName(initialName); setChoice(initialChoice); }, [initialName, initialChoice]);
  const back = <BackLink to={sourceHref(sourceId)}>{item?.name ?? t('ux.sources.tab.mine')}</BackLink>;
  if (src.loading) return <>{back}<Spinner /></>;
  if (!config || !source || !item) return <>{back}<PageHead title={t('ux.sources.gone')} sub={t('ux.sources.gone.text')} /></>;

  const collection = kind === 'link' ? 'bindings' : 'sources';
  const index = kind === 'link' ? bindingIndex : sourceIndex;
  const row = kind === 'link' ? binding : source;
  const idKey = kind === 'link' ? 'binding_id' : 'source_id';
  const objectKind = OBJECT_COLLECTIONS.find(entry => entry.collection === collection)?.kind;
  const target = () => rowsMode && objectKind && row ? { kind: objectKind, id: str(row[idKey]) } : undefined;
  const changed = name !== initialName || choice !== initialChoice;

  const check = () => {
    if (!row) return;
    const next: JsonObject = { ...row, ...(name ? { display_name: name } : {}), [kind === 'link' ? 'source_id' : 'dependency_id']: choice };
    if (kind !== 'link' && !choice) delete next.dependency_id;
    setChange({ config: setAt(config, `/${collection}/${index}`, next), target: target(), title: t(`ux.sources.${kind}.title`), summary: t('ux.sources.checkSummary', { name: name || item.name }) });
  };
  const copy = () => {
    if (!row) return;
    const rows = asArray(config[collection]).filter(isObject);
    const next = { ...clone(row), [idKey]: uniqueName(`${str(row[idKey])}_kopie`, rows.map(entry => str(entry[idKey]))), display_name: t('ux.sources.copyOf', { name: name || item.name }) };
    setChange({ config: setAt(config, `/${collection}`, [...asArray(config[collection]), next] as Json), title: t('ux.sources.copy'), summary: t('ux.sources.copySummary', { name: str(next.display_name) }) });
  };
  const remove = () => {
    setRemoving(false);
    const without = (list: Json | undefined, keep: (entry: JsonObject) => boolean) => asArray(list).filter(entry => !isObject(entry) || keep(entry));
    const next = kind === 'link' ? { ...config, bindings: without(config.bindings, entry => entry.binding_id !== binding?.binding_id) }
      : kind === 'needs' ? { ...config, dependencies: without(config.dependencies, entry => entry.dependency_id !== source.dependency_id) }
      : { ...config, sources: without(config.sources, entry => entry.source_id !== sourceId), bindings: without(config.bindings, entry => entry.source_id !== sourceId) };
    setChange({ config: next as Registry, target: kind === 'edit' && bindings.some(entry => entry.source_id === sourceId) ? undefined : target(), title: t('ux.sources.remove'), summary: t('ux.sources.removeSummary', { name: item.name }) });
  };
  const sharedDependency = kind === 'needs' && !!source.dependency_id && sourcesUsingDependency(config, str(source.dependency_id)).length > 1;
  const nothingNeeded = kind === 'needs' && !source.dependency_id;
  const contractNames = item.contracts.map(contract => contract.name).join(', ');
  const technical = kind === 'link' ? `/sources/bindings?tab=bindings&binding_id=${encodeURIComponent(str(binding?.binding_id))}`
    : kind === 'needs' ? `/sources/dependencies?tab=dependencies&dependency_id=${encodeURIComponent(str(dependencies[dependencyIndex]?.dependency_id))}`
    : `/sources/technical?source_id=${encodeURIComponent(sourceId)}`;
  const addNew = kind === 'link' ? '/sources/bindings' : kind === 'needs' ? '/sources/dependencies' : '/sources/devices?new=1';

  return <>
    {back}
    <PageHead title={t(`ux.sources.${kind}.title`)} sub={t(`ux.sources.${kind}.sub`)} />
    <ReadOnlyNotice what={t('features.sources.SourcesPage.sources_bindings_613cff')} />
    <Grid>
      <Card className="space-y-3">
        {!row ? <p>{t('ux.sources.link.none')}</p> : <>
          <Field label={t('ux.sources.name')}>{props => <Input {...props} maxLength={128} value={name} onChange={event => setName(event.target.value)} />}</Field>
          <Field label={t('ux.sources.answer')}>{props => <Select {...props} value={kind === 'edit' ? 'kind' : choice} disabled={kind === 'edit'} onChange={event => setChoice(event.target.value)}>
            {kind === 'edit' ? <option value="kind">{answerKind(source)}</option>
              : kind === 'link' ? items.map(entry => <option key={entry.id} value={entry.id}>{entry.name}</option>)
              : <>{nothingNeeded && <option value="">{t('ux.sources.dependency.none')}</option>}{dependencies.map(entry => <option key={str(entry.dependency_id)} value={str(entry.dependency_id)}>{dependencyName(entry)}</option>)}</>}
          </Select>}</Field>
          {kind === 'edit' && <p className="ux-small">{t('ux.sources.answer.fixed')}</p>}
          <Actions>
            <Button onClick={copy}>{t('ux.sources.copy')}</Button>
            {!nothingNeeded && <Button disabled={sharedDependency} disabledReason={t('ux.sources.needs.shared')} onClick={() => setRemoving(true)}>{t('ux.sources.remove')}</Button>}
            <Button variant="primary" disabled={!changed} disabledReason={t('ux.sources.unchanged')} onClick={check}>{t('ux.manual.check')}</Button>
          </Actions>
        </>}
      </Card>
      <Rows>
        {item.contracts.map(contract => <Row key={contract.id} title={t('ux.sources.contract', { name: contract.name })} to={contractHref(contract.id)} />)}
        <Row title={t('ux.sources.toSource')} to={sourceHref(sourceId)} />
        <Row title={t('ux.sources.createNew')} to={addNew} />
        {row && <Row title={t('ux.sources.allSettings')} to={technical} />}
      </Rows>
    </Grid>
    <ConfirmDialog open={removing} onOpenChange={setRemoving} title={t('ux.sources.remove.ask')}
      description={item.contracts.length ? <span className="text-warn">{t('ux.sources.remove.consequence', { names: contractNames })}</span> : t('ux.sources.remove.unused')}
      confirmLabel={t('ux.sources.remove.confirm')} onConfirm={remove} />
    {change && <DraftEditor base={config} input={change.config} dirty={!deepEqual(change.config, config)} title={change.title} objectTarget={change.target}
      plan={() => ({ config: change.config })} onClose={() => setChange(null)} onSaved={() => setChange(null)}>
      <p>{change.summary}</p>
    </DraftEditor>}
  </>;
}
