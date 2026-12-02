import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { ElapsedTime } from '@/components/ElapsedTime';
import { uuid } from '@/lib/uuid';
import { Dialog } from '@/components/ui/dialog';
import { FieldChanges } from '@/components/FieldChanges';
import { PreviewSections } from '@/components/PreviewSections';
import { fieldLabel } from '@/i18n/codes';
import { Notice } from '@/components/ui/layout';
import { describeError } from '@/lib/api';
import { refreshRevisionViews } from '@/lib/queries';
import { t } from '@/i18n';
import { previewObject, saveObject, type ObjectPreview, type ObjectSaved, type PlannedObject } from './objectSave';

const SHOWN = 10;

/**
 * Row storage (ADR 0035): an editor's change is one object. The preview names what
 * the save affects; saving writes exactly this object, or reports why it cannot.
 */
export function ObjectSaveDialog({ item, onClose, onSaved }: { item: PlannedObject; onClose: () => void; onSaved: (saved: ObjectSaved) => void }) {
  const client = useQueryClient();
  const [preview, setPreview] = useState<ObjectPreview | null>(null);
  const [state, setState] = useState<'previewing' | 'ready' | 'saving'>('previewing');
  const [error, setError] = useState('');
  const [started, setStarted] = useState(Date.now);
  const [requestId] = useState(uuid);

  useEffect(() => {
    let current = true;
    previewObject(item)
      .then(result => { if (current) { setPreview(result); setState('ready'); } })
      .catch(failure => { if (current) { setError(describeError(failure)); setState('ready'); } });
    return () => { current = false; };
  }, [item]);

  const save = async () => {
    if (!preview) return;
    setState('saving');
    setStarted(Date.now());
    setError('');
    try {
      const saved = await saveObject(item, preview, requestId);
      await refreshRevisionViews(client, 'registry');
      onSaved(saved);
    } catch (failure) {
      setError(describeError(failure));
      setState('ready');
    }
  };

  const shown = preview?.affected_contracts.slice(0, SHOWN) ?? [];
  return (
    <Dialog
      open
      onOpenChange={open => !open && state !== 'saving' && onClose()}
      title={t(`b38.objects.title.${item.kind}`, { id: item.id })}
      description={t('b38.objects.description')}
      footer={<>
        <Button disabled={state === 'saving'} onClick={onClose}>{t('common.cancel')}</Button>
        <Button variant="primary" disabled={state !== 'ready' || !preview?.preview_id} onClick={() => void save()}>
          {state === 'saving' ? t('b38.objects.saving') : t('b38.objects.save')}
        </Button>
      </>}
    >
      <div className="space-y-3 text-sm">
        {state === 'previewing' && <p role="status">{t('b38.objects.previewing')}</p>}
        {preview && <PreviewSections changes={<>
          <FieldChanges changes={preview.field_changes ?? []} />
          <p>{t(`b38.objects.operation.${preview.operation}`)}</p>
          {!preview.field_changes?.length && preview.changed_fields.length > 0 && <p>{t('b38.objects.fields', { fields: preview.changed_fields.map(fieldLabel).join(', ') })}</p>}
        </>} contracts={<>
          <p>{preview.affected_count === 0 ? t('b38.objects.noneAffected') : t('b38.objects.affected', { count: preview.affected_count })}</p>
          {shown.length > 0 && <ul className="list-disc pl-5">{shown.map(id => <li key={id}><code>{id}</code></li>)}</ul>}
          {preview.affected_count > shown.length && <p className="text-muted">{t('b38.objects.more', { count: preview.affected_count - shown.length })}</p>}
        </>} />}
        {state === 'saving' && <p role="status">{t('b38.objects.savingDetail')}</p>}
        {state !== 'ready' && <ElapsedTime since={started} />}
        {error && <Notice tone="bad">{error}</Notice>}
      </div>
    </Dialog>
  );
}
