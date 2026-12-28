import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Field, Input, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { ClassField, type ClassValue } from '../ClassFields';
import { catalogKey, classWord } from '../pages/data';
import {
  appChoice, compatibleParent, episodeNumber, kindsAbove, nameOf, PART_SIZE, readRows, rowChange, rowsRequest, titleId, useTitles,
  type Kind, type LibraryCatalog, type RowChange, type Title,
} from './data';
import { AppField, classHelp, className, matchesKind, MediaKindField, ParentPicker, setValue } from './fields';
import { useLibraryWrite } from './LibraryWrite';

type Action = 'group' | 'detach' | 'kind' | 'app' | 'numbers' | 'effect' | 'delete';
type Change = { identity: string; version: number | null; change: RowChange };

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
  const [app, setApp] = useState('');
  const [season, setSeason] = useState('');
  const [episode, setEpisode] = useState('');
  const apps = useTitles(catalog, {}).data?.app_labels;
  const [error, setError] = useState('');
  // A large selection is saved part by part; each part shows its own preview.
  const [parts, setParts] = useState<{ rows: Change[]; next: number } | null>(null);
  const read = useQuery({
    queryKey: ['catalog-entries', 'library-selection', catalogKey(catalog), selection.map(titleId)],
    queryFn: async ({ signal }) => {
      const rows = new Map((await readRows(catalog, selection.map(item => item.identity), signal))
        .map(row => [row.identity, row]));
      return selection.map(item => {
        const current = rows.get(item.identity);
        return { item: current?.entry ? { ...item, ...current.entry } : null, version: current?.row_version ?? null };
      });
    },
    staleTime: 0,
    refetchOnWindowFocus: false,
    // Between two parts the selection was just saved; the prepared changes stay as they are.
    enabled: !parts,
  });
  const first = selection[0]!;
  const sameArea = selection.every(row => row.scope === first.scope && row.media_type === first.media_type
    && row.signal_type === first.signal_type && (kindsAbove(row.media_kind).length > 0 || !row.catalog_metadata?.app_id || !first.catalog_metadata?.app_id || row.catalog_metadata.app_id === first.catalog_metadata.app_id));
  const definitions = (catalog.class_definitions ?? []).filter(definition =>
    selection.every(row => matchesKind(definition.class_key, row.media_kind)));
  const field = definitions.find(definition => definition.class_key === dimension);
  const possible = action === 'group' ? sameArea && !!target : action === 'detach' ? selection.some(item => item.master_identity) :
    action === 'kind' ? kind !== undefined : action === 'app' ? !!app.trim() :
    action === 'numbers' ? episodeNumber(season) !== null || episodeNumber(episode) !== null : action === 'delete' || valueChosen;
  const guard = useEditorGuard(possible || writer.busy, onClose, writer.busy);
  const loading = !parts && (read.isPending || read.isFetching);
  const disabled = writer.busy || !!writer.locked || loading || read.isError;
  const partCount = parts ? Math.ceil(parts.rows.length / PART_SIZE) : 0;
  const checkPart = (rows: Change[], index: number) => {
    const part = rows.slice(index * PART_SIZE, (index + 1) * PART_SIZE);
    void writer.check(catalog, {
      ...rowsRequest(catalog),
      changes: part.map(row => row.change),
      row_versions: Object.fromEntries(part.map(row => [row.identity, row.version])),
    }, () => {
      if ((index + 1) * PART_SIZE < rows.length) { setParts({ rows, next: index + 1 }); return; }
      guard.finish();
      onSaved();
    }, failure => setError(describeError(failure)));
  };
  const prepare = () => {
    if (writer.busy || writer.locked) return;
    if (parts) { checkPart(parts.rows, parts.next); return; }
    if (disabled) return;
    const rows: Change[] = [];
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
      } else if (action === 'delete') {
        change.tombstone = true;
        change.deleted = true;
      } else if (action === 'app') {
        const choice = appChoice(app, apps);
        if (item.app_override?.app_id === choice?.app_id) continue;
        change.app_override = choice;
      } else if (action === 'numbers') {
        const nextSeason = episodeNumber(season), nextEpisode = episodeNumber(episode);
        const current = item.catalog_metadata;
        if ((nextSeason === null || current?.media_season === nextSeason)
          && (nextEpisode === null || current?.media_episode === nextEpisode)) continue;
        if (nextSeason !== null) change.season_override = nextSeason;
        if (nextEpisode !== null) change.episode_override = nextEpisode;
      } else if (field) {
        if (change.class_values[field.class_key] === value) continue;
        change.class_values = setValue(change.class_values, field.class_key, value);
      } else {
        const next = typeof value === 'string' && value ? value : null;
        if (item.master_key) { setError(t('mediathek.incompatible')); return; }
        if (change.classification === next) continue;
        change.classification = next;
      }
      rows.push({ identity: item.identity, version, change });
    }
    if (!rows.length) { setError(t('mediathek.unchanged')); return; }
    setError('');
    if (rows.length > PART_SIZE) setParts({ rows, next: 0 });
    checkPart(rows, 0);
  };
  return <>
    <Dialog open size="lg" title={t('mediathek.bulk')} description={t('mediathek.selected', { count: selection.length })}
      onOpenChange={shown => { if (!shown) guard.requestClose(); }}
      footer={<><Button disabled={writer.busy} onClick={() => guard.requestClose()}>{t('mediathek.cancel')}</Button>
        <Button variant="primary" disabled={!possible || disabled} onClick={prepare}>{parts ? t('mediathek.checkPart', { part: parts.next + 1, parts: partCount }) : t('mediathek.check')}</Button></>}>
      <div className="space-y-4">
        {loading && <Spinner />}
        {read.isError && <Notice tone="bad">{describeError(read.error)} <Button onClick={() => void read.refetch()}>{t('mediathek.retry')}</Button></Notice>}
        {error && <Notice tone="bad">{error}</Notice>}
        {parts ? <Notice tone="info">{t('mediathek.partSaved', { part: parts.next, parts: partCount })}</Notice>
          : selection.length > PART_SIZE && <Notice tone="info">{t('mediathek.partsHint', { count: PART_SIZE })}</Notice>}
        <ul className="list-disc break-words pl-5 text-sm">{selection.slice(0, 100).map(item => <li key={titleId(item)}>{nameOf(item)}</li>)}</ul>
        {selection.length > 100 && <p className="text-sm text-muted">{t('mediathek.andMore', { count: selection.length - 100 })}</p>}
        <Field label={t('mediathek.action')}>{props => <Select {...props} value={action} disabled={disabled || !!parts}
          onChange={event => { setAction(event.target.value as Action); setError(''); }}>
          <option value="group">{t('mediathek.group')}</option>
          <option value="detach">{t('mediathek.detach')}</option>
          <option value="kind">{t('mediathek.changeKind')}</option>
          <option value="app">{t('mediathek.changeApp')}</option>
          <option value="numbers">{t('mediathek.changeNumbers')}</option>
          <option value="effect">{t('mediathek.changeEffect')}</option>
          <option value="delete">{t('mediathek.delete')}</option>
        </Select>}</Field>
        {action === 'group' && (sameArea ? <div className="flex flex-wrap items-center gap-2">
          <Button disabled={disabled} onClick={() => setPicker(true)}>{t('mediathek.chooseParent')}</Button>
          {target && <span className="break-all">{nameOf(target)}</span>}
        </div> : <Notice tone="warn">{t('mediathek.incompatible')}</Notice>)}
        {action === 'detach' && <p>{t('mediathek.detachHelp')}</p>}
        {action === 'delete' && <p>{t('mediathek.deleteHelp')}</p>}
        {action === 'kind' && <MediaKindField value={kind ?? ''} disabled={disabled} onChange={setKind} />}
        {action === 'kind' && kind === undefined && <Button disabled={disabled} onClick={() => setKind('')}>{t('mediathek.resetKind')}</Button>}
        {action === 'app' && <AppField id="bulk-apps" value={app} known={apps} disabled={disabled} onChange={setApp} />}
        {action === 'numbers' && <div className="space-y-2">
          <div className="grid grid-cols-2 gap-3">
            <Field label={t('mediathek.season')}>{props => <Input {...props} type="number" min={0} max={99999} disabled={disabled} value={season}
              onChange={event => setSeason(event.target.value)} />}</Field>
            <Field label={t('mediathek.episode')}>{props => <Input {...props} type="number" min={0} max={99999} disabled={disabled} value={episode}
              onChange={event => setEpisode(event.target.value)} />}</Field>
          </div>
          <p className="text-sm text-muted">{t('mediathek.numbersHelp')}</p>
        </div>}
        {action === 'effect' && (catalog.class_definitions?.length ? <>
          <Field label={t('mediathek.effectField')}>{props => <Select {...props} value={dimension} disabled={disabled}
            onChange={event => { setDimension(event.target.value); setValueChosen(false); setValueChoice(undefined); }}>
            <option value="">{t('mediathek.chooseEffect')}</option>
            {definitions.map(definition => <option key={definition.class_key} value={definition.class_key}>{className(definition)}</option>)}
          </Select>}</Field>
          {field && <><ClassField definition={field} label={className(field)} value={value} emptyLabel={t('mediathek.inherit')} disabled={disabled}
            hint={classHelp(field.class_key) || undefined} onChange={next => { setValueChosen(true); setValueChoice(next); }} />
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
