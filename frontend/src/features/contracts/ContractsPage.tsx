import { t as uiText } from '@/i18n';
import { createColumnHelper, type CellContext } from '@tanstack/react-table';
import { Plus, Search } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { DataTable } from '@/components/DataTable';
import { LayoutPanel, PanelLayout } from '@/components/PanelLayout';
import { Button } from '@/components/ui/button';
import { Field, Input, Select } from '@/components/ui/form';
import { ID_HINT, ID_LIMIT, validIdentifier } from '@/lib/identifiers';
import { Empty, PageHeader, Panel, Spinner } from '@/components/ui/layout';
import { ReadOnlyNotice } from '@/features/authoring/DraftBar';
import { asArray, str, uniqueName } from '@/features/authoring/model';
import { refOptions, typeCatalog, typeKey } from '@/features/authoring/catalog';
import { ContractEditor } from '@/editors/RegistryObjects';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { useWorkingDocument } from '@/features/authoring/WorkingDocument';
import { DraftEditor, useEditorBase } from '@/features/authoring/DraftEditor';
import { setAt, isObject, type JsonObject } from '@/lib/json';
import { useLive } from '@/lib/live-context';
import type { Envelope } from '@/lib/types';
import { useActiveRevision, useCapabilities, useObjectStorage } from '@/lib/queries';
import { useHaCatalog } from '@/features/sources/useHaCatalog';
import { CONTRACT_CATEGORIES, contractState, contractSources, contractTitle, contractValue, currentContractEnvelope, fieldsForContract, type ContractCategory } from './presentation';
import { ContractStateChip } from './ContractStateChip';
import { DeviceWizard } from '@/features/sources/DeviceWizard';
import { CategoryBadge, CategorySelect, RoomBadge, useEditorial } from '@/features/editorial/Editorial';
import { useRouteFilters } from '@/lib/route-filters';
import { ObjectActions } from '@/features/authoring/ObjectActions';
import { SourceProblems } from './SourceProblems';
import { groupedInputs } from './presentation';
import { fieldLabel } from '@/i18n/codes';
import { NO_ROOM, groupItems, roomKey, type Category, type Room } from '@/features/editorial/model';
import './contracts-list.css';

export function ContractsTabs() {
  return null;
}

interface Row {
  id: string;
  contract: JsonObject;
  name: string;
  type: string;
  template: string;
  version: number;
  enabled: boolean;
  envelope: Envelope | null;
  value: string;
  source: string;
  sourceInputs: ReturnType<typeof groupedInputs>;
  draftOnly: boolean;
  stale: boolean;
  category: Category;
  room: Room;
}

const col = createColumnHelper<Row>();

function ContractActionCell({ row }: CellContext<Row, unknown>) {
  const navigate = useNavigate();
  const { id, contract } = row.original;
  return <div onClick={event => event.stopPropagation()} onKeyDown={event => event.stopPropagation()}>
    <ObjectActions collection="contracts" idKey="contract_id" value={contract} editing={false} toggle menu identity onEdit={() => navigate(`/contracts/view/${encodeURIComponent(id)}?edit=1`)} />
  </div>;
}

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

export default function ContractsPage() {
  const src = useAuthoringSource();
  const doc = useWorkingDocument();
  const [params, setParams] = useSearchParams();
  const live = useLive();
  const active = useActiveRevision();
  const rowsMode = useObjectStorage();
  const caps = useCapabilities();
  const ha = useHaCatalog(asArray(src.config?.bindings).filter(isObject).some(binding => isObject(binding.adapter) && String(binding.adapter.kind).startsWith('ha_')));
  const navigate = useNavigate();
  const metadata = useEditorial();
  const route = useRouteFilters();
  const [categoryFilter, setCategoryFilter] = route.field<Category | ''>('category', '');
  const [roomFilter, setRoomFilter] = route.field('room', ''); const [groupBy, setGroupBy] = route.field<'none' | 'category' | 'room'>('group', 'none');
  const [search, setSearch] = route.field('q', '');
  const [typeFilter, setTypeFilter] = route.field('type', '');
  const overviewFilter = params.get('filter');
  const [enabledFilter, setEnabledFilter] = route.field<'all' | 'on' | 'off'>('enabled', ['active', 'healthy', 'degraded'].includes(overviewFilter ?? '') ? 'on' : overviewFilter === 'off' ? 'off' : 'all');
  const [healthFilter, setHealthFilter] = route.field<'all' | ContractCategory>('health', CONTRACT_CATEGORIES.includes(overviewFilter as ContractCategory) ? overviewFilter as ContractCategory : 'all');
  const [creating, setCreating] = useState(false);
  const [moreFilters, setMoreFilters] = useState(false);
  const requested = useRef(false);
  const start = () => setCreating(true);
  useEffect(() => {
    if (params.get('new') !== '1') { requested.current = false; return; }
    if (requested.current || !active.isSuccess || src.loading) return;
    requested.current = true;
    const next = new URLSearchParams(params); next.delete('new'); setParams(next, { replace: true });
    void start();
  }, [params, setParams, active.isSuccess, src.loading]);

  const configured = asArray(src.config?.contracts).filter(isObject);
  const activeContracts = asArray(active.data?.config?.contracts).filter(isObject);
  const activeTypes = typeCatalog(caps.data, active.data?.config);
  const rows: Row[] = configured.map((c) => {
    const id = str(c.contract_id);
    const activeContract = activeContracts.find(item => item.contract_id === id);
    const candidate = live.contracts?.[id];
    const envelope = activeContract ? currentContractEnvelope(candidate, active.data?.revision, live.registryRevision, rowsMode) : null;
    return {
      id,
      contract: c,
      category: metadata.item({ kind: 'contract', id }).category,
      room: metadata.item({ kind: 'contract', id }).room,
      name: contractTitle(c),
      type: str(c.type_id),
      template: src.types.find(item => item.type_id === c.type_id && item.type_version === c.type_version)?.displayName || str(c.type_id),
      version: Number(c.type_version),
      enabled: c.enabled !== false,
      envelope,
      value: rowsMode && !envelope && c.enabled !== false
        ? uiText(live.contracts === null || live.registryRevision !== active.data?.revision ? 'b39.contracts.updating' : 'b39.contracts.noValue')
        : contractValue(envelope, activeContract ? fieldsForContract(activeContract, active.data?.config ?? null, activeTypes) : {}),
      source: groupedInputs(contractSources(id, src.config, ha.entities)).map(source => source.name).join(', ') || uiText('alpha7.contract.noSource'),
      sourceInputs: groupedInputs(contractSources(id, src.config, ha.entities)),
      draftOnly: !rowsMode && src.source === 'draft' && active.data !== undefined && !activeContract,
      stale: live.stale || live.registryRevision !== active.data?.revision,
    };
  });
  const typeOptions = [...new Map(rows.map(row => [row.type, row.template])).entries()]
    .sort((left, right) => left[1].localeCompare(right[1], 'de'));
  const term = search.trim().toLocaleLowerCase('de');
  const matchFields = (row: Row) => !term ? [] : [
    ['alpha7.contract.name', row.name],
    ['b39.contracts.identifier', row.id],
    ['a2.read.template', `${row.template} ${row.type}`],
    ['alpha7.contract.source', row.source],
    ['alpha9.room.label', row.room.name],
  ].filter(([, value]) => value?.toLocaleLowerCase('de').includes(term)).map(([label]) => uiText(label!));
  const filtered = rows.filter(
    (r) =>
      (!categoryFilter || r.category === categoryFilter) && (!roomFilter || roomKey(r.room) === roomFilter) &&
      (!term || matchFields(r).length > 0) &&
      (!typeFilter || r.type === typeFilter) &&
      (enabledFilter === 'all' || (enabledFilter === 'on') === r.enabled) &&
      (healthFilter === 'all' || (rowsMode && healthFilter === 'draft') || contractState(r.envelope, r.enabled, r.draftOnly).category === healthFilter),
  );

  const roomOptions = [...new Map(rows.map(row => [roomKey(row.room), row.room])).entries()];
  const groups = groupItems(filtered, row => groupBy === 'category' ? row.category : groupBy === 'room' ? roomKey(row.room) : 'all');
  const legacyColumns = [
    col.display({ id: 'actions', header: uiText('b22.object.actions'), cell: cell => { const object = configured.find(row => row.contract_id === cell.row.original.id)!; return <div onClick={event => event.stopPropagation()} onKeyDown={event => event.stopPropagation()}><ObjectActions collection="contracts" idKey="contract_id" value={object} editing={false} toggle onEdit={() => navigate(`/contracts/view/${encodeURIComponent(cell.row.original.id)}?edit=1`)} /></div>; } }),
    col.accessor(row => row.name || row.id, { id: 'name', header: uiText('alpha7.contract.name'), cell: cell => <div className="min-w-0"><Link to={`/contracts/view/${encodeURIComponent(cell.row.original.id)}`} title={cell.row.original.id} className="block whitespace-normal font-medium hover:text-fg [overflow-wrap:anywhere]" onClick={event => event.stopPropagation()}>{cell.getValue()}</Link></div> }),
    col.accessor('category', { header: uiText('alpha9.category.label'), cell: cell => <CategoryBadge category={cell.getValue()} /> }),
    col.accessor('room', { header: uiText('alpha9.room.label'), cell: cell => <RoomBadge room={cell.getValue()} /> }),
    col.accessor('value', { header: uiText('alpha7.contract.value'), cell: cell => <span className="tabular-nums">{cell.getValue()}</span> }),
    col.accessor(row => row.envelope?.contract_health ?? '', { id: 'state', header: uiText('alpha7.contract.state'), cell: cell => <ContractStateChip envelope={cell.row.original.envelope} enabled={cell.row.original.enabled} draftOnly={cell.row.original.draftOnly} stale={cell.row.original.stale} /> }),
    col.accessor('source', { header: uiText('alpha7.contract.source'), cell: cell => <div className="flex flex-col gap-2" onClick={event => event.stopPropagation()} onKeyDown={event => event.stopPropagation()}>{cell.row.original.sourceInputs.length ? cell.row.original.sourceInputs.map(input => <div key={`${input.kind}:${input.id}`}><span className="text-xs text-muted">{uiText(`beta16.inputs.${input.kind}`)}: </span><Link to={input.href} aria-label={uiText('beta16.inputs.link', { name: input.name, kind: uiText(`beta16.inputs.${input.kind}`) })} className="hover:underline">{input.name}</Link>{input.members.length > 1 && <details><summary>{uiText('b22.inputs.count', { count: input.members.length })}</summary><ul>{input.members.map(member => <li key={member.ref}>{fieldLabel(member.inputName)}</li>)}</ul></details>}</div>) : cell.getValue()}</div> }),
  ];
  const columns = rowsMode ? [
    col.accessor(row => row.name || row.id, {
      id: 'name', header: uiText('alpha7.contract.name'), cell: ({ row }) => {
        const { id, name, sourceInputs } = row.original;
        const matched = matchFields(row.original);
        return <div className="min-w-0">
          <Link to={`/contracts/view/${encodeURIComponent(id)}`} className="block whitespace-normal font-medium [overflow-wrap:anywhere] hover:underline" onClick={event => event.stopPropagation()}>{name || id}</Link>
          <p className="mt-1 text-xs text-muted">{uiText('b39.contracts.inputs', { count: sourceInputs.length })}</p>
          {matched.length > 0 && <p className="mt-1 text-xs text-muted">{uiText('b39.contracts.match', { fields: matched.join(', ') })}</p>}
        </div>;
      },
    }),
    legacyColumns[4]!,
    legacyColumns[5]!,
    legacyColumns[3]!,
    col.display({
      id: 'actions', header: uiText('b22.object.actions'), cell: ContractActionCell,
    }),
  ] : legacyColumns;
  const healthSelect = <Field label={uiText('alpha7.contract.state')}>{props => <Select {...props} className="w-full max-w-48" value={healthFilter === 'draft' && rowsMode ? 'all' : healthFilter} onChange={(e) => setHealthFilter(e.target.value as typeof healthFilter)}>
    <option value="all">{uiText('features.contracts.ContractsPage.jede_gesundheit_b848a7')}</option>
    {CONTRACT_CATEGORIES.filter(category => !rowsMode || category !== 'draft').map(category => <option key={category} value={category}>{uiText(`alpha7.contract.state.${category === 'degraded' ? 'limited' : category}`)}</option>)}
  </Select>}</Field>;

  return (
    <>
      <PageHeader pinAction={rowsMode}
        title={uiText(rowsMode ? 'b39.contracts.mine' : 'features.contracts.ContractsPage.contracts_definitionen_499616')}
        description={uiText(rowsMode ? 'b39.contracts.intro' : 'alpha9.pages.contracts')}
        actions={
          <Button variant="primary" disabled={doc.starting || src.loading || !active.isSuccess} disabledReason={uiText('alpha7.copy.inProgress')} onClick={start}>
            <Plus size={15} /> {uiText("features.contracts.ContractsPage.neue_instanz_e3e518")}</Button>
        }
      />
      {doc.starting && <p role="status" className="mb-3 text-sm text-muted">{uiText('alpha7.draft.preparing')}</p>}
      <ContractsTabs />
      <ReadOnlyNotice what={uiText("features.contracts.ContractsPage.contract_instanzen_1a0c12")} />
      <PanelLayout view="contracts"><LayoutPanel id="filters" title={uiText("features.contracts.ContractsPage.filter_638e24")}><Panel>
        <div className="flex flex-wrap items-end gap-3 p-3">
          <div className="relative min-w-0 flex-1 basis-56">
            <Search size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-faint" />
            <Input aria-label={uiText("features.contracts.ContractsPage.contracts_suchen_453163")} className="pl-8" placeholder={uiText(rowsMode ? 'b39.contracts.search' : 'features.contracts.ContractsPage.suchen_nach_id_name_typ_43b8d8')} value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          {rowsMode && healthSelect}
          {rowsMode && <Button aria-expanded={moreFilters} onClick={() => setMoreFilters(!moreFilters)}>{uiText('b39.moreFilters')}</Button>}
          {(!rowsMode || moreFilters) && <>
          <div className="w-48"><CategorySelect value={categoryFilter} onChange={setCategoryFilter} all /></div>
          <Field label={uiText('alpha9.room.label')}>{props => <Select {...props} className="w-48" value={roomFilter} onChange={event => setRoomFilter(event.target.value)}><option value="">{uiText('alpha9.room.all')}</option>{roomOptions.map(([key, room]) => <option key={key} value={key}>{room.mode === 'none' ? uiText('alpha9.room.none') : room.name}</option>)}</Select>}</Field>
          <Field label={uiText("features.contracts.ContractsPage.aktivierung_90ba1a")}>{props => <Select {...props} aria-label={uiText("features.contracts.ContractsPage.aktivierung_90ba1a")} className="w-40" value={enabledFilter} onChange={(e) => setEnabledFilter(e.target.value as typeof enabledFilter)}>
            <option value="all">{uiText("features.contracts.ContractsPage.alle_3801a3")}</option>
            <option value="on">{uiText("features.contracts.ContractsPage.aktiviert_acb27b")}</option>
            <option value="off">{uiText("features.contracts.ContractsPage.deaktiviert_10f33e")}</option>
          </Select>}</Field>
          <Field label={uiText("features.contracts.ContractsPage.typ_1b0241")}>{props => <Select {...props} aria-label={uiText("features.contracts.ContractsPage.typ_1b0241")} className="w-52" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="">{uiText("features.contracts.ContractsPage.alle_typen_83162a")}</option>
            {typeOptions.map(([id, label]) => (
              <option key={id} value={id}>{rowsMode ? label : id}</option>
            ))}
          </Select>}</Field>
          {!rowsMode && <Field label={uiText("features.contracts.ContractsPage.gesundheit_1c7f2f")}>{props => <Select {...props} aria-label={uiText("features.contracts.ContractsPage.gesundheit_1c7f2f")} className="w-44" value={healthFilter} onChange={(e) => setHealthFilter(e.target.value as typeof healthFilter)}>
            <option value="all">{uiText("features.contracts.ContractsPage.jede_gesundheit_b848a7")}</option>
            {CONTRACT_CATEGORIES.map(category => <option key={category} value={category}>{uiText(`alpha7.contract.state.${category === 'degraded' ? 'limited' : category}`)}</option>)}
          </Select>}</Field>}
          <Field label={uiText('alpha9.editorial.group')}>{props => <Select {...props} className="w-52" value={groupBy} onChange={event => setGroupBy(event.target.value as typeof groupBy)}><option value="none">{uiText('alpha9.editorial.noGrouping')}</option><option value="category">{uiText('alpha9.category.group')}</option><option value="room">{uiText('alpha9.room.group')}</option></Select>}</Field>
          </>}
        </div>
      </Panel></LayoutPanel><LayoutPanel id="instances" title={uiText("features.contracts.ContractsPage.contract_instanzen_1a0c12")}><Panel>
        {src.loading && configured.length === 0 ? (
          <Spinner />
        ) : (
          <div className={rowsMode ? 'contract-list' : undefined}>{(groups.length ? groups : [['empty', []] as [string, Row[]]]).map(([key, members]) => <section key={key}>
            {groupBy !== 'none' && members[0] && <h2 className="border-b border-line bg-raised px-4 py-3">{groupBy === 'category' ? <CategoryBadge category={members[0].category} /> : <RoomBadge room={members[0].room} />}</h2>}
          <DataTable
            caption={uiText("features.contracts.ContractsPage.contract_instanzen_1a0c12")}
            className={rowsMode ? 'contract-list-table' : undefined}
            data={members}
            columns={columns}
            getRowId={(r) => r.id}
            onRowClick={(r) => navigate(`/contracts/view/${encodeURIComponent(r.id)}`)}
            empty={
              <Empty title={rows.length === 0 ? uiText("features.contracts.ContractsPage.noch_keine_contract_instanzen_c7f1ae") : uiText("features.contracts.ContractsPage.keine_treffer_6df7e9")}>
                {rows.length === 0 ? uiText(rowsMode ? 'b39.contracts.empty' : "features.contracts.ContractsPage.legen_sie_in_einem_draft_die_erste_instanz_an_od_1842ad") : uiText("features.contracts.ContractsPage.filter_oder_suche_anpassen_3493b0")}
              </Empty>
            }
          /></section>)}</div>
        )}
      </Panel>
      </LayoutPanel></PanelLayout>
      <SourceProblems rows={filtered} config={src.config} />
      {live.stale && live.contracts && <p className="mt-2 text-xs text-warn">{uiText("features.contracts.ContractsPage.live_zustand_moglicherweise_veraltet_57c06a")}{live.connection}).</p>}
      <NewContractDialog open={creating} onOpenChange={setCreating} onCreated={(id, needsInputs) => navigate(`/contracts/view/${encodeURIComponent(id)}?tab=config${needsInputs ? '&edit=1' : ''}`)} />
    </>
  );
}

export { typeKey };
