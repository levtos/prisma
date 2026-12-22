import { useEffect, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { changeLines, changedFields, type ChangeLine } from '@/components/changeLines';
import { IssueList } from '@/features/registry/IssueList';
import { t } from '@/i18n';
import { fieldLabel } from '@/i18n/codes';
import { ApiError, describeError } from '@/lib/api';
import { deepEqual, isObject } from '@/lib/json';
import { refreshRevisionViews, useActiveRevision } from '@/lib/queries';
import { confirmSaved } from '@/lib/saved';
import { uuid } from '@/lib/uuid';
import { consumersOfContract } from './usage';
import { asArray, str } from './model';
import { nameOfObject, nameOfReference } from './names';
import { previewObject, readObjectRow, saveObject, type ObjectPreview, type ObjectSaved, type PlannedObject } from './objectSave';
import { SaveFrame, stateOfError, type SaveState } from './SaveFrame';

const SHOWN = 6;

/**
 * Row storage (ADR 0035): an editor's change is one object. The preview names what
 * the save affects; saving writes exactly this object, or reports why it cannot.
 */
export function ObjectSaveDialog({ item: planned, title, action, message, extra = [], lines: given, onClose, onSaved }: {
  item: PlannedObject; title?: ReactNode; action?: string;
  /** A consequence in words that replaces the list of changed fields. */
  message?: ReactNode;
  /** Differences that belong to the save but not to the object itself, such as room and group. */
  extra?: ChangeLine[];
  /** Replaces the worked-out differences. */
  lines?: ChangeLine[];
  onClose: () => void; onSaved: (saved: ObjectSaved) => void;
}) {
  const client = useQueryClient();
  const [item, setItem] = useState(planned);
  const [preview, setPreview] = useState<ObjectPreview | null>(null);
  const [state, setState] = useState<SaveState>('checking');
  const active = useActiveRevision();
  const [error, setError] = useState<unknown>(null);
  const [note, setNote] = useState('');
  const [started, setStarted] = useState<number>();
  const [requestId, setRequestId] = useState(uuid);
  const config = active.data?.config ?? null;

  const failed = (failure: unknown, saving: boolean) => { const special = stateOfError(failure, saving); setError(special ? null : failure); setState(special ?? (saving && preview ? 'ready' : 'blocked')); };
  useEffect(() => {
    let current = true;
    setState('checking'); setPreview(null);
    previewObject(item).then(result => { if (!current) return; setPreview(result); setState(result.preview_id ? 'ready' : 'blocked'); })
      .catch(failure => { if (current) failed(failure, false); });
    return () => { current = false; };
  }, [item]);

  const done = async (saved: ObjectSaved) => { await refreshRevisionViews(client, 'registry'); confirmSaved(); onSaved(saved); };
  const save = async () => {
    if (!preview) return;
    setState('saving'); setStarted(Date.now()); setError(null); setNote('');
    try { await done(await saveObject(item, preview, requestId)); }
    catch (failure) { failed(failure, true); }
  };
  const read = async () => {
    try { return await readObjectRow(item.kind, item.id); }
    catch (failure) { if (failure instanceof ApiError && failure.status === 404) return null; throw failure; }
  };
  /** After a lost answer: look at what is stored instead of sending the change again. */
  const check = async () => {
    setNote('');
    try {
      const row = await read();
      if (deepEqual(row?.payload ?? null, item.payload)) await done({ object_id: item.id, row_version: row?.row_version ?? 0, affected_contracts: preview?.affected_count ?? 0 });
      else if ((row?.row_version ?? null) === (preview?.row_version ?? null)) { setNote(t('ux.save.notSaved')); setState('ready'); }
      else setState('conflict');
    } catch { setNote(t('ux.save.unclear.still')); }
  };
  /** Somebody else saved in between: put only my own changes on top of the new state and show the difference again. */
  const compare = async () => {
    try {
      const row = await read();
      const mine = item.payload === null ? null : { ...row?.payload, ...Object.fromEntries(changedFields(item.basis ?? {}, item.payload).map(change => [change.field, change.after])) };
      setRequestId(uuid());
      setItem({ ...item, payload: mine, basis: row?.payload ?? null, rowVersion: row?.row_version ?? null });
    } catch (failure) { failed(failure, false); }
  };

  const name = str(item.payload?.display_name as string | undefined) || nameOfObject(config, item.kind, item.id);
  const operation = preview?.operation ?? (item.payload === null ? 'delete' : undefined);
  const known = (preview?.field_changes ?? []).filter(change => change.field !== `${item.kind}_id`);
  const lines = given && operation ? given : message ? [] : operation === 'create' ? [{ label: name, text: t('ux.save.isNew') }, ...changeLines(known.filter(change => Array.isArray(change.after)), nameOfReference(config))]
    : operation === 'delete' ? [{ label: name, text: t('ux.save.isGone') }]
      : [...changeLines(known, nameOfReference(config)), ...extra];
  const unchanged = state === 'ready' && operation === 'update' && !message && !lines.length && !preview?.changed_fields.length;
  const others = preview?.affected_contracts.filter(id => id !== item.id) ?? [];
  // A message without differences already names the direct readers; only further ones are worth a second line.
  const told = !!message && !given && others.length <= consumersOfContract(config, item.id).length;
  const collection = item.kind === 'dependency' ? 'dependencies' : `${item.kind}s`;
  const objects = asArray(config?.[collection]).filter(isObject);
  const issues = error instanceof ApiError ? error.issues.map(issue => {
    const index = objects.findIndex(object => object[`${item.kind}_id`] === issue.object_id);
    return index < 0 ? issue : { ...issue, path: `/${collection}/${index}${issue.path}` };
  }) : [];
  return <SaveFrame state={unchanged ? 'same' : state} action={action ?? (operation === 'delete' ? t('ux.save.delete', { name }) : undefined)} danger={operation === 'delete'} since={started} sub={title && !message ? undefined : operation === 'update' && !message ? name : undefined}
    title={title ?? (operation === 'create' ? t(`ux.save.create.${item.kind}`) : operation === 'delete' ? t('ux.save.delete', { name }) : undefined)}
    lines={lines} affected={told ? [] : others.slice(0, SHOWN).map(id => nameOfObject(config, 'contract', id))} affectedCount={told ? 0 : others.length}
    note={note || (error != null && !issues.length ? describeError(error) : undefined)} onBack={onClose} onSave={() => void save()} onCompare={() => void compare()} onCheck={() => void check()}>
    {message && <p>{message}</p>}
    {operation === 'update' && !message && !lines.length && !!preview?.changed_fields.length && <p>{t('b38.objects.fields', { fields: preview.changed_fields.map(fieldLabel).join(', ') })}</p>}
    {issues.length > 0 && <IssueList issues={issues} config={config} />}
  </SaveFrame>;
}
