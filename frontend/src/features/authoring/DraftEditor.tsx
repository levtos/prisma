import { useEffect, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Notice } from '@/components/ui/layout';
import { invalidDurations } from '@/components/SecondsField';
import { DiffView } from '@/features/registry/DiffView';
import { IssueList } from '@/features/registry/IssueList';
import type { EditorialEntry } from '@/features/editorial/model';
import { ApiError, describeError } from '@/lib/api';
import { deepEqual } from '@/lib/json';
import { keys, useActiveRevision, useObjectStorage, validateConfig } from '@/lib/queries';
import type { Draft, Registry, RevisionRow, ValidationResult } from '@/lib/types';
import { t } from '@/i18n';
import { useEditorGuard } from './EditorGuard';
import { applyEditorChanges, EditorInputError, SavedDraftAccepted } from './editorChanges';
import { IssuesProvider } from './issues';
import { ObjectSaveDialog } from './ObjectSaveDialog';
import { BatchSaveDialog } from './BatchSaveDialog';
import { objectBasis, plannedObject, readObjectRow, type PlannedObject } from './objectSave';
import { useWorkingDocument } from './WorkingDocument';
import { emptyRegistry } from './model';

export function useEditorBase(override?: Registry) {
  const doc = useWorkingDocument();
  const active = useActiveRevision();
  const rows = useObjectStorage();
  const [base] = useState(() => override ?? (!rows && doc.editing ? doc.config : null) ?? active.data?.config ?? emptyRegistry());
  return base;
}

export function EffectStrip({ effect }: { effect: 'draft' | 'catalog' | 'restart' }) {
  return <p className="mb-3 rounded border border-line px-3 py-2 text-sm text-muted">{t(`a2.edit.effect.${effect}`)}</p>;
}

export interface EditorCandidate {
  config: Registry;
  editorial?: EditorialEntry[];
}

interface DraftEditorProps {
  title: ReactNode;
  description?: ReactNode;
  size?: 'md' | 'lg' | 'xl';
  base: Registry;
  dirty: boolean;
  /** Changes to this value invalidate the previous check. */
  input: unknown;
  plan: () => EditorCandidate;
  ready?: boolean;
  footer?: ReactNode;
  otherEditors?: (leave: (next: () => void) => void) => ReactNode;
  children: ReactNode;
  onClose: () => void;
  onNavigateAway?: () => void;
  /** The saved draft; on row storage the saved configuration of the one changed object. */
  onSaved?: (saved: Pick<Draft, 'config'>) => void;
  onApply?: (config: Registry) => void;
  templateDraft?: boolean;
  objectTarget?: Pick<PlannedObject, 'kind' | 'id'>;
}

export function DraftEditor({ title, description, size, base, dirty, input, plan, ready = true, footer, otherEditors, children, onClose, onNavigateAway, onSaved, onApply, templateDraft = false, objectTarget }: DraftEditorProps) {
  const doc = useWorkingDocument();
  const cache = useQueryClient();
  const rows = useObjectStorage();
  const [revision] = useState(() => cache.getQueryData<RevisionRow | null>(keys.active)?.revision ?? 0);
  const [batch, setBatch] = useState<EditorCandidate | null>(null);
  const immediate = rows && !templateDraft && !onApply;
  const [opening, setOpening] = useState<{ version?: number; error?: string }>({});
  const targetKind = objectTarget?.kind;
  const targetId = objectTarget?.id;
  const needsRow = immediate && targetKind !== undefined && targetId !== undefined;
  useEffect(() => {
    if (!needsRow) return;
    let mounted = true;
    setOpening({});
    readObjectRow(targetKind, targetId).then(row => {
      if (!mounted) return;
      if (!deepEqual(row.payload, objectBasis(base, { kind: targetKind, id: targetId, payload: null }))) {
        setOpening({ error: describeError(new ApiError(409, 'object_version_conflict', [], targetId)) });
        void cache.invalidateQueries({ queryKey: keys.export });
        return;
      }
      setOpening({ version: row.row_version });
    }).catch(failure => {
      if (mounted) setOpening({ error: describeError(failure) });
    });
    return () => { mounted = false; };
  }, [needsRow, targetKind, targetId, base, cache]);
  const [objectPlan, setObjectPlan] = useState<{ item: PlannedObject; config: Registry } | null>(null);
  const [action, setAction] = useState<'check' | 'save' | null>(null);
  const [error, setError] = useState('');
  const [check, setCheck] = useState<{ input: unknown; config: Registry; result: ValidationResult } | null>(null);
  const busy = action !== null || doc.starting || doc.saving;
  const guard = useEditorGuard(dirty, onClose, action === 'save', onNavigateAway);
  const result = check && deepEqual(check.input, input) ? check : null;

  const rowObject = ({ config, editorial }: EditorCandidate): boolean => {
    if (!immediate) return false;
    const planned = plannedObject(base, config);
    if (!planned) return false;
    const metadata = editorial?.[0];
    if (metadata && (editorial?.length !== 1 || planned.payload === null || planned.kind !== 'contract' ||
        metadata.object.kind !== 'contract' || metadata.object.id !== planned.id)) return false;
    const rowVersion = planned.kind === targetKind && planned.id === targetId ? opening.version : undefined;
    setObjectPlan({ item: { ...planned, rowVersion, basis: objectBasis(base, planned), editorial: metadata }, config });
    return true;
  };

  const run = async (next: 'check' | 'save') => {
    if (invalidDurations.size) { setError(t('b4.time.precision')); return; }
    setAction(next);
    setError('');
    let submitted: Registry | undefined;
    try {
      const candidate = plan();
      submitted = candidate.config;
      if (next === 'check') {
        try {
          const result = await validateConfig(candidate.config, true);
          setCheck({ input, config: candidate.config, result });
        } catch (failure) {
          if (!(failure instanceof ApiError) || failure.kind !== 'validation') throw failure;
          setCheck({ input, config: candidate.config, result: { valid: false, issues: failure.issues } });
        }
      } else if (onApply) {
        onApply(candidate.config);
        guard.finish();
      } else if (immediate) {
        if (!rowObject(candidate)) setBatch(candidate);
      } else {
        await doc.ensureDraft();
        const saved = await doc.editAndSave(target => {
          submitted = applyEditorChanges(base, candidate.config, target);
          return submitted;
        }, candidate.editorial);
        guard.finish();
        onSaved?.(saved);
      }
    } catch (failure) {
      if (failure instanceof SavedDraftAccepted) guard.finish();
      else if (submitted && failure instanceof ApiError && failure.kind === 'validation' && failure.issues.length) {
        setCheck({ input, config: submitted, result: { valid: false, issues: failure.issues } });
      } else setError(failure instanceof EditorInputError ? failure.message : describeError(failure));
    }
    finally { setAction(null); }
  };

  return <>
    <Dialog open onOpenChange={shown => !shown && guard.requestClose()} title={title} description={description} size={size} footer={<>
      {action !== 'save' && footer}
      {action !== 'save' && otherEditors?.(guard.requestClose)}
      <Button disabled={action === 'save'} onClick={() => guard.requestClose()}>{t('common.cancel')}</Button>
      {!immediate && <Button disabled={busy || !ready} onClick={() => void run('check')}>{t('a2.edit.check')}</Button>}
      <Button variant="primary" disabled={busy || !ready || !dirty || (needsRow && opening.version === undefined)} onClick={() => void run('save')}>{t(immediate ? 'b38.objects.preview' : onApply ? 'a2.edit.apply' : 'a2.edit.save')}</Button>
    </>}>
      <EffectStrip effect={immediate ? 'catalog' : 'draft'} />
      <IssuesProvider value={result?.result.issues ?? []} config={result?.config}><fieldset className="min-w-0" disabled={action === 'save'}>{children}</fieldset></IssuesProvider>
      {action === 'check' && <p role="status">{t('alpha7.draft.checking')}</p>}
      {result && <div className="mt-4 space-y-3">
        {result.result.valid && <Notice tone="ok">{t('alpha7.draft.noErrors')}</Notice>}
        <IssueList issues={[...result.result.issues, ...(result.result.warnings ?? [])]} config={result.config} />
        {result.result.diff && <DiffView diff={result.result.diff} config={result.config} />}
      </div>}
      {needsRow && opening.version === undefined && !opening.error && <p role="status">{t('b38.objects.opening')}</p>}
      {needsRow && opening.error && <p role="alert" className="mt-3 text-sm text-bad">{opening.error}</p>}
      {error && <p role="alert" className="mt-3 text-sm text-bad">{error}</p>}
    </Dialog>
    {guard.confirmation}
    {batch && <BatchSaveDialog edit={batch} revision={revision} onClose={() => setBatch(null)} onSaved={() => {
      const { config } = batch;
      setBatch(null); guard.finish(); onSaved?.({ config });
    }} />}
    {objectPlan && <ObjectSaveDialog item={objectPlan.item} onClose={() => setObjectPlan(null)} onSaved={() => { const { config } = objectPlan; setObjectPlan(null); guard.finish(); onSaved?.({ config }); }} />}
  </>;
}
