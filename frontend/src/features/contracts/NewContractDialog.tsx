import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Field, Input, Select } from '@/components/ui/form';
import { ContractEditor } from '@/editors/RegistryObjects';
import { refOptions, typeKey } from '@/features/authoring/catalog';
import { DraftEditor, useEditorBase } from '@/features/authoring/DraftEditor';
import { asArray, str, uniqueName } from '@/features/authoring/model';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { CategorySelect, useEditorial } from '@/features/editorial/Editorial';
import { NO_ROOM, type Category } from '@/features/editorial/model';
import { DeviceWizard } from '@/features/sources/DeviceWizard';
import { t as uiText } from '@/i18n';
import { ID_HINT, ID_LIMIT, validIdentifier } from '@/lib/identifiers';
import { isObject, setAt, type JsonObject } from '@/lib/json';
import { useObjectStorage } from '@/lib/queries';

/** The complete contract editor for a new contract, opened from a template or by "Alles selbst einstellen". */
export function NewContractDialog({ open, onOpenChange, onCreated, initialManual = false }: { open: boolean; onOpenChange: (o: boolean) => void; onCreated: (id: string, needsInputs: boolean) => void; initialManual?: boolean }) {
  const [manual, setManual] = useState(initialManual);
  const change = (next: boolean) => { if (!next) setManual(initialManual); onOpenChange(next); };
  return <><DeviceWizard open={open && !manual} onOpenChange={change} title={uiText('alpha7.overview.newContract')} contract="new" onAdded={result => result.contractId && onCreated(result.contractId, false)} manualOption={leave => <Button onClick={() => leave(() => setManual(true))}>{uiText('alpha7.device.withoutDevice')}</Button>} />{open && manual && <ManualNewContractDialog onOpenChange={change} onCreated={id => onCreated(id, true)} />}</>;
}

function ManualNewContractDialog({ onOpenChange, onCreated }: { onOpenChange: (o: boolean) => void; onCreated: (id: string) => void }) {
  const src = useAuthoringSource();
  const base = useEditorBase();
  const ids = asArray(base.contracts).filter(isObject).map((c) => str(c.contract_id));
  const rows = useObjectStorage();
  const [id, setId] = useState('');
  const [type, setType] = useState('');
  const [draftContract, setDraftContract] = useState<JsonObject | null>(null);
  const metadata = useEditorial(); const [category, setCategory] = useState<Category | null>(null);
  const availableTypes = src.types.filter(entry => entry.lifecycle !== 'retired');
  const chosen = availableTypes.find((t) => t.key === type) ?? availableTypes[0];
  const selectedCategory = category ?? metadata.item({ kind: 'template', id: chosen?.type_id ?? '' }).category;
  const contract = draftContract ?? {
    contract_id: id, type_id: chosen?.type_id ?? '', type_version: chosen?.type_version ?? 1,
    enabled: true, inputs: [], parameters: {},
  };
  const contractId = str(contract.contract_id).trim();
  const taken = ids.includes(contractId);
  const valid = validIdentifier(contractId) && !taken && !!chosen && !metadata.isPending && !metadata.isError;
  return (
    <DraftEditor base={base} dirty={!!contractId || !!type || category !== null || draftContract !== null} input={[contract, selectedCategory]} ready={valid}
      onClose={() => onOpenChange(false)} onSaved={() => onCreated(contractId)}
      title={uiText("features.contracts.ContractsPage.neue_contract_instanz_a62401")}
      description={uiText("features.contracts.ContractsPage.eine_instanz_bindet_einen_typ_paket_typ_oder_dek_e77e04")}
      plan={() => {
        const object = { kind: 'contract' as const, id: contractId };
        return {
          config: setAt(base, '/contracts', [...asArray(base.contracts), { ...contract, contract_id: contractId }]),
          editorial: [{ object, category: selectedCategory, room: NO_ROOM, expected_editorial_version: metadata.item(object).editorial_version }],
        };
      }}
    >
      <div className="flex flex-col gap-4">
        {rows ? <>
          <ContractEditor value={contract} pointer={`/contracts/${ids.length}`} types={availableTypes} refs={refOptions(base, src.types, contractId)}
            onChange={next => {
              const nextType = typeKey(str(next.type_id), Number(next.type_version));
              if (nextType !== chosen?.key) {
                setType(nextType);
                setCategory(null);
                setDraftContract({ ...next, inputs: [] });
              } else setDraftContract(next);
            }} />
          {taken && <p role="alert">{uiText("features.contracts.ContractsPage.diese_id_ist_bereits_vergeben_20f34e")}</p>}
        </> : <>
        <Field label={uiText("features.contracts.ContractsPage.contract_id_f9f7ff")} hint={ID_HINT} errors={taken ? [{ code: 'duplicate_identity', message: uiText("features.contracts.ContractsPage.diese_id_ist_bereits_vergeben_20f34e") }] : id && !validIdentifier(id.trim()) ? [{ code: 'identity_invalid', message: ID_HINT }] : []}>
          {(p) => <Input {...p} autoFocus maxLength={ID_LIMIT} value={id} placeholder={uniqueName(uiText('alpha7.copy.newContractId'), ids)} onChange={(e) => setId(e.target.value)} />}
        </Field>
        <Field label={uiText("features.contracts.ContractsPage.typ_version_1b7183")}>
          {(p) => (
            <Select {...p} value={chosen?.key ?? ''} onChange={(e) => { setType(e.target.value); setCategory(null); }}>
              {availableTypes.map((t) => (
                <option key={t.key} value={t.key}>{t.type_id} {uiText("features.contracts.ContractsPage.v_0bb917")}{t.type_version} {t.declarative ? uiText("features.contracts.ContractsPage.definition_393327") : uiText("features.contracts.ContractsPage.paket_d2cfa9")}</option>
              ))}
            </Select>
          )}
        </Field>
        </>}
        <CategorySelect value={selectedCategory} onChange={value => setCategory(value || 'other')} />
      </div>
    </DraftEditor>
  );
}
