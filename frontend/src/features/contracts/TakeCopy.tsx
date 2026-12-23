import { GitBranchPlus } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Button } from '@/components/ui/button';
import { DraftEditor } from '@/features/authoring/DraftEditor';
import { asArray, asObject, emptyRegistry, str, uniqueName } from '@/features/authoring/model';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { useWorkingDocument } from '@/features/authoring/WorkingDocument';
import { t } from '@/i18n';
import { fieldLabel } from '@/i18n/codes';
import { clone, setAt, type JsonObject } from '@/lib/json';
import { useCapabilities } from '@/lib/queries';
import type { Registry } from '@/lib/types';

/** Turns a built-in template into one of your own. Nothing changes before the preview is saved. */
export function TakeCopy({ typeId, version, label }: { label?: string; typeId: string; version: string }) {
  const src = useAuthoringSource(true);
  const doc = useWorkingDocument();
  const caps = useCapabilities();
  const navigate = useNavigate();
  const [copy, setCopy] = useState<{ base: Registry; definition: JsonObject } | null>(null);
  const source = caps.data?.types.find(type => type.type_id === typeId && String(type.type_version) === version && !type.definition);
  if (!source?.editable_copy) return null;
  const start = () => {
    const base = src.config ?? emptyRegistry();
    const ids = [...asArray(base.definitions).map(raw => str(asObject(raw).type_id)), ...(caps.data?.types ?? []).map(type => type.type_id)];
    const id = uniqueName('vertrag.' + typeId.replaceAll('.', '_'), ids);
    setCopy({ base, definition: { ...clone(source.editable_copy!), type_id: id, type_version: 1, display_name: fieldLabel(typeId) } });
  };
  return <>
    <Button variant="primary" disabled={src.loading || doc.starting || doc.saving} onClick={start}><GitBranchPlus size={14} />{label ?? t('a2.rules.takeCopy')}</Button>
    {copy && <DraftEditor templateDraft base={copy.base} input={copy.definition} dirty
      plan={() => ({ config: setAt(copy.base, '/definitions', [...asArray(copy.base.definitions), copy.definition]) })}
      title={label ?? t('a2.rules.takeCopy')} onClose={() => setCopy(null)}
      onSaved={() => navigate('/templates/details/' + encodeURIComponent(str(copy.definition.type_id)) + '/1/all')}>
      <p>{t('a2.rules.takeCopyHelp', { name: fieldLabel(typeId) })}</p>
    </DraftEditor>}
  </>;
}
