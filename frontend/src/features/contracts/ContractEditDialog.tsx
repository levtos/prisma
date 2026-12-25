import { readableName } from '@/features/ask/shipped';
import { useState } from 'react';
import { Trash2 } from 'lucide-react';
import { useNavigate } from 'react-router';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/dialog';
import { ContractEditor } from '@/editors/RegistryObjects';
import { refOptions, typeCatalog, typeKey } from '@/features/authoring/catalog';
import { DraftEditor } from '@/features/authoring/DraftEditor';
import { asArray, asObject, fieldCompatible, str } from '@/features/authoring/model';
import { ObjectActions } from '@/features/authoring/ObjectActions';
import { consumersOfContract } from '@/features/authoring/usage';
import { DeviceWizard } from '@/features/sources/DeviceWizard';
import { effectiveRule, ownRule } from '@/features/sources/freshness';
import { t as uiText } from '@/i18n';
import { clone, deepEqual, isObject, setAt } from '@/lib/json';
import { useCapabilities } from '@/lib/queries';
import type { Registry } from '@/lib/types';
import { ContractTemplateLink } from './ContractReadLinks';
import { OpeningHeartbeatSettings } from './OpeningHeartbeatSettings';

/** Every single setting of a contract, including inputs, template version and refresh. */
export function ContractEditDialog({ contractId, base, onClose }: { contractId: string; base: Registry; onClose: () => void }) {
  const caps = useCapabilities(); const navigate = useNavigate();
  const [editor, setConfig] = useState(() => ({ base, config: clone(base) }));
  const [removing, setRemoving] = useState(false); const [deviceInput, setDeviceInput] = useState<string | null>(null);
  const apply = (update: (config: Registry) => Registry) => setConfig(current => ({ ...current, config: update(current.config) }));
  const editingIndex = asArray(editor.config.contracts).findIndex(row => isObject(row) && row.contract_id === contractId);
  const editingPointer = `/contracts/${editingIndex}`;
  const editingContract = editingIndex >= 0 ? asObject(asArray(editor.config.contracts)[editingIndex]) : null;
  const editTypes = typeCatalog(caps.data, editor.config); const refs = refOptions(editor.config, editTypes, contractId);
  const editingType = editTypes.find(t => t.key === typeKey(str(editingContract?.type_id), Number(editingContract?.type_version)));
  const consumers = consumersOfContract(editor.base, contractId);
  const alternatives = editTypes.filter(candidate => candidate.key === editingType?.key || asArray(editingContract?.inputs).filter(isObject).every(input => {
    const declared = candidate.inputs.find(slot => slot.name === input.name);
    const schema = refs.find(ref => ref.value === input.ref)?.schema;
    return declared && (!schema || !declared.schema || fieldCompatible(schema, declared.schema));
  }));
  const refreshBindings = asArray(editor.config.bindings).filter(isObject);
  const refreshSources = asArray(editor.config.sources).filter(isObject).map(source => {
    const bindingIndex = refreshBindings.findIndex(binding => binding.source_id === source.source_id);
    const refresh = asObject(refreshBindings[bindingIndex]?.refresh);
    return { id: str(source.source_id), name: readableName(str(source.display_name)) || str(source.source_id), bindingIndex: bindingIndex >= 0 ? bindingIndex : undefined,
      profile: refresh.profile === 'entity_poll' || refresh.profile === 'companion_location' && refresh.permission_confirmed === true ? str(refresh.profile) : undefined };
  });
  return <>
      <DraftEditor objectTarget={{ kind: 'contract', id: contractId }} base={editor.base} input={editor.config} dirty={!deepEqual(editor.base, editor.config)} plan={() => ({ config: editor.config })} onClose={onClose} onSaved={() => { if (!editingContract) navigate('/contracts/list/all'); }} size="xl" title={uiText('a2.read.editContract')} footer={editingContract && <>
        <Button size="sm" variant="danger" onClick={() => setRemoving(true)}><Trash2 size={14} /> {uiText('features.contracts.ContractDetailPage.entfernen_382837')}</Button>
        <ObjectActions key={contractId} collection="contracts" idKey="contract_id" value={editingContract} editing rename={false} onLocalPatch={patch => apply(c => setAt(c, editingPointer, { ...editingContract, ...patch }))} config={editor.config} toggle />
      </>}>
        {editingContract ? <>
          <p className="text-sm text-muted">{uiText('a2.read.calculationInTemplate')}{' '}<ContractTemplateLink contract={editingContract} config={editor.config} />{' '}{uiText('a2.read.changeTemplateVersion')}</p>
          <ContractEditor identityLocked value={editingContract} pointer={editingPointer} types={alternatives} refs={refs} refreshSources={refreshSources} onChange={next => apply(c => ({ ...setAt(c, editingPointer, next), ...(next.refresh_plan !== undefined ? { config_schema_version: Math.max(2, Number(c.config_schema_version ?? 1)) } : {}) }))} onAddDevice={setDeviceInput} />
          <OpeningHeartbeatSettings config={editor.config} contract={editingContract} onChange={(sourceIndex, interval) => apply(c => { const source = asObject(asArray(c.sources)[sourceIndex]); return setAt(c, `/sources/${sourceIndex}`, ownRule(source, { ...effectiveRule(c, source), interval_s: interval })); })} />
        </> : <p>{uiText('a2.edit.removalPending')}</p>}
      </DraftEditor>
      {deviceInput && <DeviceWizard open onOpenChange={open => !open && setDeviceInput(null)} contract={{ id: contractId, input: deviceInput }} expectedSchema={editingType?.inputs.find(input => input.name === deviceInput)?.schema} local={{ config: editor.config, onChange: config => apply(() => config) }} />}
      <ConfirmDialog
        open={removing}
        onOpenChange={setRemoving}
        title={uiText("features.contracts.ContractDetailPage.contract_entfernen_f6bc55")}
        description={<>„{contractId}{uiText("features.contracts.ContractDetailPage.wird_aus_dem_draft_entfernt_contracts_die_ihn_al_932341")}{consumers.length > 0 && <> {uiText("features.contracts.ContractDetailPage.betroffen_c20137")}{consumers.join(', ')}.</>}</>}
        confirmLabel={uiText("features.contracts.ContractDetailPage.entfernen_382837")}
        tone="danger"
        onConfirm={() => {
          apply(c => setAt(c, editingPointer, undefined));
          setRemoving(false);
        }}
      />
  </>;
}
