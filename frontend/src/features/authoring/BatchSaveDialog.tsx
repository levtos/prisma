import { useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { changeLines, type ChangeLine, type FieldChange } from '@/components/changeLines';
import { Checkbox, Collapsible } from '@/components/ui/controls';
import type { EditorialEntry } from '@/features/editorial/model';
import { DiffView } from '@/features/registry/DiffView';
import { IssueList } from '@/features/registry/IssueList';
import { isObject, type JsonObject } from '@/lib/json';
import { t } from '@/i18n';
import { api, ApiError, describeError, type Issue } from '@/lib/api';
import { refreshRevisionViews, useActiveRevision } from '@/lib/queries';
import { saveJob } from '@/lib/save-job';
import { confirmSaved } from '@/lib/saved';
import type { Registry, ValidationResult } from '@/lib/types';
import { uuid } from '@/lib/uuid';
import { asArray, str } from './model';
import { nameOfObject, nameOfReference } from './names';
import { OBJECT_COLLECTIONS, type ObjectKindName } from './objectSave';
import { SaveFrame, stateOfError, type SaveState } from './SaveFrame';

export type BatchEdit = { config: Registry; editorial?: EditorialEntry[] } | { portable: Record<string, unknown> } | { title_import: Record<string, unknown> };

export interface BatchPreview {
  preview_id: string;
  field_changes?: { object_id: string; fields: FieldChange[] }[];
  diff: NonNullable<ValidationResult['diff']>;
  retention_shortening: string[];
  catalog_entries: number;
}

export function previewBatch(edit: BatchEdit, revision: number, signal?: AbortSignal): Promise<BatchPreview> {
  return api('registry/batch/preview', {
    method: 'POST', interactive: true, signal, body: { ...edit, expected_active_revision: revision },
  });
}

export function saveBatch(preview: BatchPreview, requestId: string, confirmRetention = false, onWork?: (phase: string) => void): Promise<{ revision: number }> {
  return saveJob('registry/batch/save', requestId, {
    preview_id: preview.preview_id, request_id: requestId, confirm_retention: confirmRetention,
  }, onWork);
}

export function BatchSaveDialog({ edit, revision, title, extra = [], onClose, onSaved, onRecheck }: {
  edit: BatchEdit;
  revision: number;
  title?: string;
  /** Differences the server preview does not list, such as room and group. */
  extra?: ChangeLine[];
  onClose: () => void;
  onSaved: () => void;
  onRecheck?: () => void;
}) {
  const cache = useQueryClient();
  const active = useActiveRevision();
  const [preview, setPreview] = useState<BatchPreview | null>(null);
  const [state, setState] = useState<SaveState>('checking');
  const [error, setError] = useState('');
  const [issues, setIssues] = useState<Issue[]>([]);
  const [phase, setPhase] = useState('waiting');
  const [confirmed, setConfirmed] = useState(false);
  const [started, setStarted] = useState<number>();
  const [requestId, setRequestId] = useState(uuid);

  const failed = (failure: unknown, saving: boolean) => {
    const special = stateOfError(failure, saving);
    if (special === 'conflict') void refreshRevisionViews(cache, 'both');
    setState(special ?? (saving ? 'ready' : 'blocked'));
    // Only an unclear end keeps its number: that save may still have arrived. A
    // refused one is over, and the next press from this window is a new save.
    if (saving && special !== 'unclear') { setRequestId(uuid()); setStarted(undefined); }
    if (special) return;
    if (failure instanceof ApiError && failure.issues.length) setIssues(failure.issues);
    else setError(describeError(failure));
  };
  useEffect(() => {
    const controller = new AbortController();
    previewBatch(edit, revision, controller.signal).then(result => {
      if (controller.signal.aborted) return;
      setPreview(result); setState('ready');
    }).catch(failure => { if (!controller.signal.aborted) failed(failure, false); });
    return () => controller.abort();
  }, [edit, revision]);
  const open = useRef(true);
  useEffect(() => { open.current = true; return () => { open.current = false; }; }, []);
  /** The save job recovers a lost answer by its own ID, so asking again never writes twice. */
  const save = async () => {
    if (!preview) return;
    setState('saving'); setStarted(current => current ?? Date.now()); setError('');
    try {
      await saveBatch(preview, requestId, confirmed, setPhase);
      await refreshRevisionViews(cache, 'both');
      confirmSaved();
      // Whoever left for the jobs page in the meantime stays there.
      if (open.current) onSaved();
    } catch (failure) { failed(failure, true); }
  };
  const next = 'config' in edit ? edit.config : null;
  const current = active.data?.config ?? null;
  const both = [next, current];
  const name = (kind: ObjectKindName, id: string) => both.map(config => nameOfObject(config, kind, id)).find(found => found !== id) ?? id;
  const reference = (id: string) => both.map(config => nameOfReference(config)(id)).find(found => found !== id) ?? id;
  const sharedRule = (id: string) => both.flatMap(config => asArray(config?.freshness_templates).filter(isObject)).find(row => row.template_id === id)?.display_name;
  const owner = (id: string) => str(sharedRule(id)) || (OBJECT_COLLECTIONS.map(item => name(item.kind, id)).find(found => found !== id) ?? catalogName(both, id) ?? id);
  const lines: ChangeLine[] = preview ? [
    ...OBJECT_COLLECTIONS.flatMap(({ collection, kind }) => [
      ...(preview.diff.objects[collection]?.added ?? []).map(id => ({ label: name(kind, id), text: t('ux.save.isNew') })),
      ...(preview.diff.objects[collection]?.removed ?? []).map(id => ({ label: name(kind, id), text: t('ux.save.isGone') })),
    ]),
    ...(preview.field_changes ?? []).flatMap(({ object_id, fields }) => changeLines(fields, reference).map(line => ({ ...line, label: t('ux.diff.within', { outer: owner(object_id), inner: line.label }) }))),
    ...extra,
  ] : [];
  const affected = preview?.diff.affected_contracts ?? [];
  const added = new Set(preview?.diff.added ?? []);
  const restarted = (preview?.diff.possibly_invalidated_contexts ?? []).filter(id => !added.has(id));
  const nothing = state === 'ready' && !!preview && !lines.length && !affected.length && !preview.catalog_entries && !preview.retention_shortening.length && !Object.values(preview.diff.objects).some(group => group.added.length + group.removed.length + group.changed.length);
  const locked = !!preview?.retention_shortening.length && !confirmed;
  return <SaveFrame state={nothing ? 'same' : state === 'ready' && locked ? 'blocked' : state} title={title} lines={lines} since={started} job
    affected={affected.slice(0, 6).map(id => name('contract', id))} affectedCount={affected.length} note={error || undefined}
    onBack={onClose} onSave={() => void save()} onCompare={onRecheck} onCheck={() => void save()}>
    {state === 'saving' && <p role="status">{t(`work.savePhase.${phase}`)}</p>}
    {preview && preview.catalog_entries > 0 && <p>{t('b38.batch.entries', { count: preview.catalog_entries })}</p>}
    {restarted.length > 0 && <p className="text-warn">{t('ux.save.restart', { names: restarted.map(id => name('contract', id)).join(', ') })}</p>}
    {preview && preview.retention_shortening.length > 0 && <Checkbox label={t('b38.batch.retention')} checked={confirmed} onCheckedChange={setConfirmed} />}
    {preview && !nothing && <Collapsible title={t('ux.save.details')}><DiffView diff={preview.diff} config={next ?? {}} /></Collapsible>}
    {issues.length > 0 && <IssueList issues={issues} config={next} />}
  </SaveFrame>;
}

const catalogName = (configs: (JsonObject | null)[], id: string) => configs.flatMap(config => asArray(config?.catalogs)).filter(isObject).filter(row => row.catalog_id === id || `${str(row.catalog_id)}@${String(row.version)}` === id).map(row => str(row.display_name)).find(Boolean);
