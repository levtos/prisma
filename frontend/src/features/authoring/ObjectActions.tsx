import { useState } from 'react';
import { Power, PowerOff, TextCursorInput } from 'lucide-react';
import { t } from '@/i18n';
import { Button } from '@/components/ui/button';
import { EditButton } from '@/components/EditButton';
import { ConfirmDialog, Dialog } from '@/components/ui/dialog';
import { Field, Input } from '@/components/ui/form';
import { describeError } from '@/lib/api';
import { ObjectSaveDialog } from './ObjectSaveDialog';
import { OBJECT_COLLECTIONS, readObjectRow, type ObjectRow, type PlannedObject } from './objectSave';
import { isObject, type JsonObject } from '@/lib/json';
import type { Registry } from '@/lib/types';
import { asArray, str } from './model';
import { consumersOfContract, resolveRef } from './usage';
import { typeCatalog } from './catalog';
import { useCapabilities, useInfo } from '@/lib/queries';
import { useWorkingDocument } from './WorkingDocument';
import { EffectStrip } from './DraftEditor';
import { useEditorGuard } from './EditorGuard';

/** Identity, not the selected list index, owns an edit after opening a draft. */
export function patchObject(config: Registry, collection: string, key: string, id: string, patch: JsonObject): Registry {
  if (!asArray(config[collection]).some(row => isObject(row) && row[key] === id)) throw new Error(t('b22.object.missing'));
  return { ...config, [collection]: asArray(config[collection]).map(row => isObject(row) && row[key] === id ? { ...row, ...patch, [key]: id } : row) };
}

export function ObjectActions({ collection, idKey, value, editing, onEdit, onSaved, onLocalPatch, config, rename = true, toggle = false, primary = false }: {
  collection: string; idKey: string; value: JsonObject; editing: boolean;
  onEdit?: () => void | Promise<void>; onSaved?: () => void; onLocalPatch?: (patch: JsonObject) => void; config?: Registry;
  rename?: boolean; toggle?: boolean; primary?: boolean;
}) {
  const doc = useWorkingDocument();
  const caps = useCapabilities();
  const info = useInfo();
  const kind = OBJECT_COLLECTIONS.find(field => field.collection === collection)?.kind;
  const immediate = info.data?.object_storage === true && kind !== undefined && !onLocalPatch;
  const [opened, setOpened] = useState<ObjectRow<JsonObject> | null>(null);
  const [planned, setPlanned] = useState<PlannedObject | null>(null);
  const [renaming, setRenaming] = useState(false); const [name, setName] = useState('');
  const [confirming, setConfirming] = useState<'rename' | 'toggle' | null>(null);
  const [busy, setBusy] = useState(false); const [error, setError] = useState('');
  const renameGuard = useEditorGuard(renaming && name !== str(value.display_name), () => setRenaming(false), busy);
  const registry = config ?? doc.config;
  const id = str(value[idKey]); const objectName = str(value.display_name) || id;
  const affected = new Set<string>();
  const visit = (contract: string) => { for (const child of consumersOfContract(registry, contract)) if (!affected.has(child)) { affected.add(child); visit(child); } };
  if (collection === 'contracts') visit(id);
  const affectedNames = [...affected].map(target => str(asArray(registry?.contracts).filter(isObject).find(row => row.contract_id === target)?.display_name) || target);
  const types = typeCatalog(caps.data, registry);
  const requiredConsumers = collection !== 'contracts' ? [] : asArray(registry?.contracts).filter(isObject).filter(row => {
    if (row.enabled === false || row.contract_id === id) return false;
    const type = types.find(item => item.type_id === row.type_id && item.type_version === row.type_version);
    return asArray(row.inputs).filter(isObject).some(input => resolveRef(str(input.ref), registry)?.id === id && type?.inputs.some(slot => slot.name === input.name && slot.required));
  }).map(row => `${str(row.display_name) || str(row.contract_id)} (${str(row.contract_id)})`);
  const begin = async (action: 'rename' | 'toggle') => {
    setError('');
    if (!immediate || !kind) {
      if (action === 'rename') { setName(str(value.display_name)); setRenaming(true); }
      else setConfirming(action);
      return;
    }
    setBusy(true);
    try {
      const row = await readObjectRow<JsonObject>(kind, id);
      if (action === 'rename') {
        setOpened(row);
        setName(str(row.payload.display_name));
        setRenaming(true);
      } else {
        setPlanned({ kind, id, rowVersion: row.row_version, payload: { ...row.payload, enabled: row.payload.enabled === false } });
      }
    } catch (failure) { setError(describeError(failure)); }
    finally { setBusy(false); }
  };
  const submitRename = () => {
    if (immediate && kind && opened) {
      setPlanned({ kind, id, rowVersion: opened.row_version, payload: { ...opened.payload, display_name: name.trim() } });
    } else setConfirming('rename');
  };
  const save = async (patch: JsonObject) => {
    if (!editing) return;
    if (onLocalPatch) { onLocalPatch(patch); setConfirming(null); renameGuard.finish(); return; }
    setBusy(true); setError('');
    try { await doc.ensureDraft(); await doc.editAndSave(config => patchObject(config, collection, idKey, id, patch)); setConfirming(null); setRenaming(false); onSaved?.(); }
    catch (failure) { setConfirming(null); setError(describeError(failure)); }
    finally { setBusy(false); }
  };
  const disabled = busy || doc.starting || doc.saving;
  return <>
    <div className="flex flex-nowrap items-center gap-2" aria-label={t('b22.object.actions')}>
      {onEdit && (editing ? <Button variant={primary ? 'primary' : 'secondary'} disabled={disabled} onClick={() => void onEdit()}>{t('b22.object.finish')}</Button> : <EditButton variant={primary ? 'primary' : 'ghost'} disabled={disabled} onClick={() => void onEdit()} />)}
      {(editing || immediate) && rename && <Button disabled={disabled} aria-label={t('b22.object.rename')} onClick={() => void begin('rename')}><TextCursorInput size={16} aria-hidden="true" />{t('b22.object.rename')}</Button>}
      {(editing || immediate) && toggle && <Button disabled={disabled} aria-label={t(value.enabled === false ? 'b22.object.enable' : 'b22.object.disable')} onClick={() => void begin('toggle')}>{value.enabled === false ? <Power size={16} aria-hidden="true" /> : <PowerOff size={16} aria-hidden="true" />}{t(value.enabled === false ? 'b22.object.enable' : 'b22.object.disable')}</Button>}
    </div>
    {error && !renaming && <p role="alert">{error}</p>}
    <Dialog open={(editing || immediate) && renaming} onOpenChange={open => !open && renameGuard.requestClose()} title={t('b22.object.rename')} description={t('b22.object.renameHelp')} footer={<><Button disabled={busy} onClick={() => renameGuard.requestClose()}>{t('common.cancel')}</Button><Button variant="primary" disabled={busy || !name.trim() || name.trim() === str(opened?.payload.display_name ?? value.display_name)} onClick={submitRename}>{t(immediate ? 'b38.objects.preview' : onLocalPatch ? 'a2.edit.apply' : 'a2.edit.save')}</Button></>}>
      <EffectStrip effect={immediate ? 'catalog' : 'draft'} />
      <Field label={t('b22.object.name')}>{props => <Input {...props} autoFocus value={name} maxLength={128} onChange={event => setName(event.target.value)} />}</Field>
      {error && <p role="alert">{error}</p>}
    </Dialog>
    <ConfirmDialog open={editing && confirming !== null} onOpenChange={open => !open && !busy && setConfirming(null)} busy={busy} title={t(confirming === 'rename' ? 'b22.object.rename' : value.enabled === false ? 'b22.object.enable' : 'b22.object.disable')} description={confirming === 'rename' ? t('b26.object.renameConfirm', { old: objectName, next: name.trim() }) : t('b26.object.toggleConfirm', { name: objectName, action: t(value.enabled === false ? 'b22.object.enable' : 'b22.object.disable'), affected: affectedNames.join(', ') || t('b26.object.none') })} confirmLabel={t(onLocalPatch ? 'a2.edit.apply' : 'a2.edit.save')} onConfirm={() => void save(confirming === 'rename' ? { display_name: name.trim() } : { enabled: value.enabled === false })}>{confirming === 'toggle' && value.enabled !== false && requiredConsumers.length > 0 && <p>{t('b26.object.requiredConsumers', { names: requiredConsumers.join(', ') })}</p>}</ConfirmDialog>
    {planned && <ObjectSaveDialog item={planned} onClose={() => setPlanned(null)} onSaved={() => {
      setPlanned(null);
      setOpened(null);
      setRenaming(false);
      onSaved?.();
    }} />}
    {renameGuard.confirmation}
  </>;
}
