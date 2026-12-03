import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { ElapsedTime } from '@/components/ElapsedTime';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/controls';
import { Dialog } from '@/components/ui/dialog';
import { FieldChanges, type FieldChange } from '@/components/FieldChanges';
import { PreviewSections } from '@/components/PreviewSections';
import { Notice } from '@/components/ui/layout';
import type { EditorialEntry } from '@/features/editorial/model';
import { DiffView } from '@/features/registry/DiffView';
import { IssueList } from '@/features/registry/IssueList';
import { t } from '@/i18n';
import { api, ApiError, describeError, type Issue } from '@/lib/api';
import { refreshRevisionViews } from '@/lib/queries';
import { saveJob } from '@/lib/save-job';
import type { Registry, ValidationResult } from '@/lib/types';
import { uuid } from '@/lib/uuid';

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

export function BatchSaveDialog({ edit, revision, onClose, onSaved, onRecheck }: {
  edit: BatchEdit;
  revision: number;
  onClose: () => void;
  onSaved: () => void;
  onRecheck?: () => void;
}) {
  const cache = useQueryClient();
  const [preview, setPreview] = useState<BatchPreview | null>(null);
  const [error, setError] = useState('');
  const [issues, setIssues] = useState<Issue[]>([]);
  const [conflict, setConflict] = useState(false);
  const [saving, setSaving] = useState(false);
  const [phase, setPhase] = useState('waiting');
  const [checking, setChecking] = useState(true);
  const [confirmed, setConfirmed] = useState(false);
  const [started, setStarted] = useState(Date.now);
  const [requestId] = useState(uuid);

  const handleError = (failure: unknown) => {
    if (failure instanceof ApiError && failure.status === 409) {
      setConflict(true);
      void refreshRevisionViews(cache, 'both');
    }
    if (failure instanceof ApiError && failure.issues.length) setIssues(failure.issues);
    else setError(describeError(failure));
  };
  useEffect(() => {
    const controller = new AbortController();
    previewBatch(edit, revision, controller.signal).then(result => {
      if (!controller.signal.aborted) setPreview(result);
    }).catch(failure => {
      if (!controller.signal.aborted) handleError(failure);
    }).finally(() => {
      if (!controller.signal.aborted) setChecking(false);
    });
    return () => controller.abort();
  }, [edit, revision]);
  const save = async () => {
    if (!preview) return;
    setSaving(true);
    setStarted(Date.now());
    setError('');
    try {
      await saveBatch(preview, requestId, confirmed, setPhase);
      await refreshRevisionViews(cache, 'both');
      onSaved();
    } catch (failure) { handleError(failure); }
    finally { setSaving(false); }
  };
  const config = 'config' in edit ? edit.config : null;
  return <Dialog open onOpenChange={shown => !shown && !saving && onClose()} title={t('b38.batch.title')}
    description={t('b38.batch.description')} size="lg" footer={<>
      <Button disabled={saving} onClick={onClose}>{t('common.cancel')}</Button>
      {conflict && onRecheck ? <Button variant="primary" onClick={onRecheck}>{t('b39.preview.retry')}</Button> :
        <Button variant="primary" disabled={!preview || saving || conflict || !!preview.retention_shortening.length && !confirmed}
          onClick={() => void save()}>{t('b38.objects.save')}</Button>}
    </>}>
    {(checking || saving) && <p role="status">{t(checking ? 'b38.objects.previewing' : `work.savePhase.${phase}`)} <ElapsedTime since={started} /></p>}
    {preview && <PreviewSections changes={<>
      {preview.field_changes?.map(({ object_id, fields }, index) => <section key={index} className="space-y-2">
        <h4 className="font-medium">{object_id}</h4>
        <FieldChanges changes={fields} />
      </section>)}
      <DiffView diff={preview.diff} config={config ?? {}} />
      {preview.catalog_entries > 0 && <p>{t('b38.batch.entries', { count: preview.catalog_entries })}</p>}
    </>} contracts={<p>{t('b39.catalog.contractCount', { count: preview.diff.affected_contracts.length })}</p>} warnings={preview.retention_shortening.length > 0 ? <Checkbox label={t('b38.batch.retention')} checked={confirmed} onCheckedChange={setConfirmed} /> : null} />}
    {issues.length > 0 && <IssueList issues={issues} config={config} />}
    {error && <Notice tone="bad">{error}</Notice>}
  </Dialog>;
}
