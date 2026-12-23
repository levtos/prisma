import { useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { changeLines, changedFields, type ChangeLine } from '@/components/changeLines';
import type { EditorialEntry } from '@/features/editorial/model';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';
import { deepEqual, isObject } from '@/lib/json';
import { keys, useObjectStorage } from '@/lib/queries';
import { confirmSaved } from '@/lib/saved';
import type { Registry, RevisionRow } from '@/lib/types';
import { BatchSaveDialog } from './BatchSaveDialog';
import { applyEditorChanges } from './editorChanges';
import { asArray } from './model';
import { nameOfObject, nameOfReference } from './names';
import { OBJECT_COLLECTIONS, objectBasis, plannedObject, type PlannedObject } from './objectSave';
import { ObjectSaveDialog } from './ObjectSaveDialog';
import { SaveFrame, stateOfError, type SaveState } from './SaveFrame';
import { useWorkingDocument } from './WorkingDocument';

export interface SaveRequest {
  base: Registry;
  config: Registry;
  /** Room and group of a contract; saved together with it. */
  editorial?: EditorialEntry;
  /** The differences in room and group, already in words. */
  extra?: ChangeLine[];
  /** Replaces the worked-out differences, for example with the question of a new contract. */
  lines?: ChangeLine[];
  title?: ReactNode;
  action?: string;
  /** Says what follows, instead of the list of differences (switching off, removing). */
  message?: ReactNode;
}
type Open = SaveRequest & { kind: 'object'; item: PlannedObject } | SaveRequest & { kind: 'batch'; revision: number } | SaveRequest & { kind: 'small' };

/** What an edit in the draft mode changes, worked out from both states. */
function localLines({ base, config }: SaveRequest): ChangeLine[] {
  const reference = nameOfReference(config);
  return OBJECT_COLLECTIONS.flatMap(({ collection, kind, id }) => {
    const before = asArray(base[collection]).filter(isObject); const after = asArray(config[collection]).filter(isObject);
    return [
      ...after.flatMap(row => { const old = before.find(item => item[id] === row[id]); const name = nameOfObject(config, kind, String(row[id])); return !old ? [{ label: name, text: t('ux.save.isNew') }] : deepEqual(old, row) ? [] : changeLines(changedFields(old, row), reference).map(line => ({ ...line, label: t('ux.diff.within', { outer: name, inner: line.label }) })); }),
      ...before.filter(row => !after.some(item => item[id] === row[id])).map(row => ({ label: nameOfObject(base, kind, String(row[id])), text: t('ux.save.isGone') })),
    ];
  });
}

/**
 * Saving from a page: "Prüfen" opens the preview with the differences, going back
 * keeps the page with all inputs. One changed object, several objects and a change
 * of room or group only each take their own existing way to the server.
 */
export function useSave(onSaved: (request: SaveRequest) => void) {
  const rows = useObjectStorage(); const client = useQueryClient();
  const [open, setOpen] = useState<Open | null>(null);
  const close = () => setOpen(null);
  const review = (request: SaveRequest) => {
    const item = rows ? plannedObject(request.base, request.config) : null;
    if (item) setOpen({ ...request, kind: 'object', item: { ...item, basis: objectBasis(request.base, item), editorial: item.kind === 'contract' && item.payload && request.editorial?.object.id === item.id ? request.editorial : undefined } });
    else if (rows && !deepEqual(request.base, request.config)) setOpen({ ...request, kind: 'batch', revision: client.getQueryData<RevisionRow | null>(keys.active)?.revision ?? 0 });
    else setOpen({ ...request, kind: 'small' });
  };
  const done = () => { const request = open!; close(); onSaved(request); };
  const dialog = !open ? null
    : open.kind === 'object' ? <ObjectSaveDialog item={open.item} title={open.title} action={open.action} message={open.message} extra={open.extra} lines={open.lines} onClose={close} onSaved={() => { void client.invalidateQueries({ queryKey: ['editorial'] }); done(); }} />
      : open.kind === 'batch' ? <BatchSaveDialog edit={{ config: open.config, ...(open.editorial && open.extra?.length ? { editorial: [open.editorial] } : {}) }} revision={open.revision} extra={open.extra} onClose={close} onSaved={() => { void client.invalidateQueries({ queryKey: ['editorial'] }); done(); }} />
        : <SmallSave request={open} rows={rows} onClose={close} onSaved={done} />;
  return { review, dialog };
}

/** Room and group on their own, the draft mode, and "nothing changed". */
function SmallSave({ request, rows, onClose, onSaved }: { request: SaveRequest; rows: boolean; onClose: () => void; onSaved: () => void }) {
  const client = useQueryClient(); const doc = useWorkingDocument();
  const lines = request.message ? [] : request.lines ?? [...rows ? [] : localLines(request), ...request.extra ?? []];
  const [state, setState] = useState<SaveState>(lines.length || request.message ? 'ready' : 'same');
  const [note, setNote] = useState(''); const [started, setStarted] = useState<number>();
  const save = async () => {
    setState('saving'); setStarted(Date.now()); setNote('');
    try {
      if (rows) { if (request.editorial) await api('editorial', { method: 'PUT', body: { ...request.editorial } }); }
      else { await doc.ensureDraft(); await doc.editAndSave(target => applyEditorChanges(request.base, request.config, target), request.editorial && request.extra?.length ? [request.editorial] : undefined); }
      await client.invalidateQueries({ queryKey: ['editorial'] });
      if (rows) confirmSaved();
      onSaved();
    } catch (failure) { const special = stateOfError(failure, true); if (!special) setNote(describeError(failure)); setState(special === 'unclear' ? 'ready' : special ?? 'ready'); if (special === 'unclear') setNote(describeError(failure)); }
  };
  return <SaveFrame state={state} title={request.title} lines={lines} since={started} note={note || undefined} action={rows ? request.action : t('b22.object.save')} onBack={onClose} onSave={() => void save()}>{request.message && <p>{request.message}</p>}</SaveFrame>;
}
