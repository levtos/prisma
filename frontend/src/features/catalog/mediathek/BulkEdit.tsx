import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Field, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { ClassField, type ClassValue } from '../ClassFields';
import { catalogKey, classWord } from '../pages/data';
import {
  compatibleParent, nameOf, readTitle, rowChange, rowsRequest, titleId,
  type Kind, type LibraryCatalog, type RowChange, type Title,
} from './data';
import { className, matchesKind, MediaKindField, ParentPicker, setValue } from './fields';
import { useLibraryWrite } from './LibraryWrite';

type Action = 'group' | 'detach' | 'kind' | 'effect';

export function BulkEdit({ selection, catalog, onClose, onSaved }: {
  selection: Title[]; catalog: LibraryCatalog; onClose: () => void; onSaved: () => void;
}) {
  const writer = useLibraryWrite();
  const [action, setAction] = useState<Action>('group');
  const [target, setTarget] = useState<Title | null>(null);
  const [picker, setPicker] = useState(false);
  const [kind, setKind] = useState<Kind | ''>();
  const [dimension, setDimension] = useState('');
  const [value, setValueChoice] = useState<ClassValue>();
  const [valueChosen, setValueChosen] = useState(false);
  const [error, setError] = useState('');
  const read = useQuery({
    queryKey: ['catalog-entries', 'library-selection', catalogKey(catalog), selection.map(titleId)],
    queryFn: ({ signal }) => Promise.all(selection.map(async item => {
      const current = await readTitle(catalog, item.identity, signal);
      return { item: current.entry ? { ...item, ...current.entry } : null, version: current.row_version ?? null };
    })),
    staleTime: 0,
    refetchOnWindowFocus: false,
  });
  const first = selection[0]!;
  const sameArea = selection.every(row => row.scope === first.scope && row.media_type === first.media_type
    && row.signal_type === first.signal_type && (!row.catalog_metadata?.app_id || !first.catalog_metadata?.app_id || row.catalog_metadata.app_id === first.catalog_metadata.app_id));
  const definitions = (catalog.class_definitions ?? []).filter(definition =>
    selection.every(row => matchesKind(definition.class_key, row.media_kind)));
  const field = definitions.find(definition => definition.class_key === dimension);
  const possible = action === 'group' ? sameArea && !!target : action === 'detach' ? selection.some(item => item.master_identity) :
    action === 'kind' ? kind !== undefined : valueChosen;
  const guard = useEditorGuard(possible || writer.busy, onClose, writer.busy);
  const loading = read.isPending || read.isFetching;
  const disabled = writer.busy || !!writer.locked || loading || read.isError;
  const prepare = () => {
    if (disabled) return;
    const versions: Record<string, number | null> = {};
    const changes: RowChange[] = [];
    for (const { item, version } of read.data ?? []) {
      if (!item || item.tombstone) { setError(t('mediathek.selectionChanged')); return; }
      const change: RowChange = rowChange(item);
      if (action === 'group' && target) {
        if (!compatibleParent(item, target)) { setError(t('mediathek.incompatible')); return; }
        if (item.master_key === target.key) continue;
        change.master_key = target.key;
        change.classification = null;
      } else if (action === 'detach') {
        if (!item.master_key) continue;
        change.master_key = null;
      } else if (action === 'kind') {
        if ((item.media_kind_override ?? '') === kind) continue;
        change.media_kind_override = kind || null;
      } else if (field) {
        if (change.class_values[field.class_key] === value) continue;
        change.class_values = setValue(change.class_values, field.class_key, value);
      } else {
        const next = typeof value === 'string' && value ? value : null;
        if (item.master_key) { setError(t('mediathek.incompatible')); return; }
        if (change.classification === next) continue;
        change.classification = next;
      }
      versions[item.identity] = version;
      changes.push(change);
    }
    if (!changes.length) { setError(t('mediathek.unchanged')); return; }
    setError('');
    void writer.check(catalog, { ...rowsRequest(catalog), changes, row_versions: versions }, () => {
      guard.finish();
      onSaved();
    }, failure => setError(describeError(failure)));
  };
  return <>
    <Dialog open size="lg" title={t('mediathek.bulk')} description={t('mediathek.selected', { count: selection.length })}
      onOpenChange={shown => { if (!shown) guard.requestClose(); }}
      footer={<><Button disabled={writer.busy} onClick={() => guard.requestClose()}>{t('mediathek.cancel')}</Button>
        <Button variant="primary" disabled={!possible || disabled} onClick={prepare}>{t('mediathek.check')}</Button></>}>
      <div className="space-y-4">
        {loading && <Spinner />}
        {read.isError && <Notice tone="bad">{describeError(read.error)} <Button onClick={() => void read.refetch()}>{t('mediathek.retry')}</Button></Notice>}
        {error && <Notice tone="bad">{error}</Notice>}
        <ul className="list-disc break-words pl-5 text-sm">{selection.map(item => <li key={titleId(item)}>{nameOf(item)}</li>)}</ul>
        <Field label={t('mediathek.action')}>{props => <Select {...props} value={action} disabled={disabled}
          onChange={event => { setAction(event.target.value as Action); setError(''); }}>
          <option value="group">{t('mediathek.group')}</option>
          <option value="detach">{t('mediathek.detach')}</option>
          <option value="kind">{t('mediathek.changeKind')}</option>
          <option value="effect">{t('mediathek.changeEffect')}</option>
        </Select>}</Field>
        {action === 'group' && (sameArea ? <div className="flex flex-wrap items-center gap-2">
          <Button disabled={disabled} onClick={() => setPicker(true)}>{t('mediathek.chooseParent')}</Button>
          {target && <span className="break-all">{nameOf(target)}</span>}
        </div> : <Notice tone="warn">{t('mediathek.incompatible')}</Notice>)}
        {action === 'detach' && <p>{t('mediathek.detachHelp')}</p>}
        {action === 'kind' && <MediaKindField value={kind ?? ''} disabled={disabled} onChange={setKind} />}
        {action === 'kind' && kind === undefined && <Button disabled={disabled} onClick={() => setKind('')}>{t('mediathek.resetKind')}</Button>}
        {action === 'effect' && (catalog.class_definitions?.length ? <>
          <Field label={t('mediathek.effectField')}>{props => <Select {...props} value={dimension} disabled={disabled}
            onChange={event => { setDimension(event.target.value); setValueChosen(false); setValueChoice(undefined); }}>
            <option value="">{t('mediathek.chooseEffect')}</option>
            {definitions.map(definition => <option key={definition.class_key} value={definition.class_key}>{className(definition)}</option>)}
          </Select>}</Field>
          {field && <><ClassField definition={field} label={className(field)} value={value} emptyLabel={t('mediathek.inherit')} disabled={disabled}
            onChange={next => { setValueChosen(true); setValueChoice(next); }} />
            {!valueChosen && <Button disabled={disabled} onClick={() => setValueChosen(true)}>{t('mediathek.reset')}</Button>}</>}
        </> : <Field label={t('mediathek.content')}>{props => <Select {...props} value={String(value ?? '')} disabled={disabled}
          onChange={event => { setValueChoice(event.target.value); setValueChosen(true); }}>
          <option value="">{t('mediathek.chooseEffect')}</option>
          {catalog.classification_schema.values.map(item => <option key={item} value={item}>{classWord(catalog, item)}</option>)}
        </Select>}</Field>)}
      </div>
    </Dialog>
    {picker && <ParentPicker catalog={catalog} children={selection} onClose={() => setPicker(false)}
      onChoose={row => { setTarget(row); setPicker(false); }} />}
    {guard.confirmation}
  </>;
}
