import { FilePlus, Radio, Search, SlidersHorizontal } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import { StateCard } from '@/components/StateCard';
import { Actions, BackLink, Card, PageHead, Row, Rows, SearchField, Section, Stack, TextButton } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Collapsible } from '@/components/ui/controls';
import { Field, Input, Select } from '@/components/ui/form';
import { Spinner } from '@/components/ui/layout';
import { askContract, questionOfType } from '@/features/ask/ask';
import { readableName, typeName } from '@/features/ask/shipped';
import { refOptions, typeCatalog, type TypeEntry } from '@/features/authoring/catalog';
import { useEditorBase } from '@/features/authoring/DraftEditor';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { asArray, asObject, fieldCompatible, str, uniqueName, type FieldSchema } from '@/features/authoring/model';
import { nameOfReference } from '@/features/authoring/names';
import { useSave } from '@/features/authoring/useSave';
import { useEditorial } from '@/features/editorial/Editorial';
import { NO_ROOM } from '@/features/editorial/model';
import { DeviceWizard } from '@/features/sources/DeviceWizard';
import { t } from '@/i18n';
import { fieldLabel } from '@/i18n/codes';
import { ID_HINT, ID_LIMIT, validIdentifier } from '@/lib/identifiers';
import { isObject, setAt, type JsonObject } from '@/lib/json';
import { useCapabilities } from '@/lib/queries';
import { ContractParameters, missingParameters } from './ContractParameters';
import { NewContractDialog } from './NewContractDialog';

/** What kind of answer a template gives, in words instead of a technical type. */
function answerKind(entry: TypeEntry): string {
  const field: FieldSchema | undefined = entry.fields.value ?? Object.values(entry.fields)[0];
  if (field?.type === 'bool') return t('ux.new.kind.bool');
  if (field?.type === 'enum') {
    const names = asArray(field.value_catalog).map(value => str(asObject(asObject(field.legend)[String(value)]).display_name)).filter(Boolean);
    return names.length ? t(names.length > 3 ? 'ux.new.kind.enumMore' : 'ux.new.kind.enum', { names: names.slice(0, 3).join(', ') }) : t('ux.new.kind.choice');
  }
  if (field?.type === 'number') return field.unit ? t('ux.new.kind.unit', { unit: str(field.unit) }) : t('ux.new.kind.number');
  return t(field?.type === 'timestamp' ? 'ux.new.kind.time' : 'ux.new.kind.other');
}
const nameOfTemplate = (entry: TypeEntry) => typeName(entry.type_id, entry.displayName ?? '') || readableName(entry.type_id);
const titleOf = (entry: TypeEntry) => questionOfType(entry.type_id) ?? nameOfTemplate(entry);

export default function NewContractPage() {
  const { step } = useParams();
  return step === 'template' ? <Templates /> : step === 'form' ? <NewContractForm /> : <Start />;
}

function Start() {
  const navigate = useNavigate(); const [device, setDevice] = useState(false); const [complete, setComplete] = useState(false);
  const open = (id: string, query = '') => void navigate(`/contracts/view/${encodeURIComponent(id)}${query}`);
  return <>
    <BackLink to="/contracts/list/all">{t('ux.contract.all')}</BackLink>
    <PageHead title={t('ux.contracts.new')} sub={t('ux.new.sub')} />
    <Rows>
      <Row icon={Search} title={t('ux.new.device')} sub={t('ux.new.device.sub')} onClick={() => setDevice(true)} />
      <Row icon={Radio} title={t('ux.new.source')} sub={t('ux.new.source.sub')} to="/contracts/new/form" />
      <Row icon={FilePlus} title={t('ux.new.template')} sub={t('ux.new.template.sub')} to="/contracts/new/template" />
      <Row icon={SlidersHorizontal} title={t('ux.new.complete')} sub={t('ux.new.complete.sub')} onClick={() => setComplete(true)} />
    </Rows>
    <DeviceWizard open={device} onOpenChange={setDevice} title={t('ux.contracts.new')} contract="new" onAdded={result => result.contractId && open(result.contractId)} manualOption={leave => <Button onClick={() => leave(() => { setDevice(false); void navigate('/contracts/new/template'); })}>{t('ux.new.template')}</Button>} />
    {complete && <NewContractDialog initialManual open onOpenChange={setComplete} onCreated={(id, needsInputs) => open(id, `?tab=config${needsInputs ? '&edit=1' : ''}`)} />}
  </>;
}

function useTemplates() {
  const base = useEditorBase(); const caps = useCapabilities();
  const types = useMemo(() => typeCatalog(caps.data, base), [caps.data, base]);
  const latest = new Map<string, TypeEntry>();
  for (const entry of types) if (entry.lifecycle !== 'retired' && !entry.type_id.startsWith('test.')) { const old = latest.get(entry.type_id); if (!old || old.type_version < entry.type_version) latest.set(entry.type_id, entry); }
  return { base, types, pending: caps.isPending, templates: [...latest.values()].sort((a, b) => Number(!questionOfType(a.type_id)) - Number(!questionOfType(b.type_id)) || titleOf(a).localeCompare(titleOf(b), 'de')) };
}

function Templates() {
  const { templates, pending } = useTemplates(); const [query, setQuery] = useState('');
  const hits = templates.filter(entry => `${titleOf(entry)} ${entry.displayName ?? ''} ${entry.type_id}`.toLocaleLowerCase('de').includes(query.trim().toLocaleLowerCase('de')));
  return <>
    <BackLink to="/contracts/new">{t('ux.contracts.new')}</BackLink>
    <PageHead title={t('ux.new.template.title')} sub={t('ux.new.template.pick')} />
    <Stack>
      <SearchField label={t('ux.new.template.search')} value={query} onChange={event => setQuery(event.target.value)} />
      {pending ? <Card><Spinner /></Card> : hits.length ? [true, false].map(asks => { const rows = hits.filter(entry => !!questionOfType(entry.type_id) === asks); return rows.length > 0 && <Section key={String(asks)} title={t(asks ? 'ux.new.questions' : 'ux.new.others')}><Rows>{rows.map(entry => <Row key={entry.key} title={titleOf(entry)} sub={questionOfType(entry.type_id) ? `${answerKind(entry)} · ${nameOfTemplate(entry)}` : answerKind(entry)} to={`/contracts/new/form?type=${encodeURIComponent(entry.key)}`} />)}</Rows></Section>; })
        : <StateCard title={t('ux.contracts.nothing')} text={t('ux.new.template.none')} note={t('ux.contracts.nothing.note')}><Button onClick={() => setQuery('')}>{t('ux.contracts.showAll')}</Button></StateCard>}
    </Stack>
  </>;
}

function NewContractForm() {
  const { base, types, templates, pending } = useTemplates(); const [params] = useSearchParams(); const navigate = useNavigate(); const editorial = useEditorial();
  const preset = params.get('type') ?? '';
  const [source, setSource] = useState(''); const [typeKey, setTypeKey] = useState(preset); const [inputs, setInputs] = useState<Record<string, string>>({});
  const [name, setName] = useState(''); const [identifier, setIdentifier] = useState(''); const [parameters, setParameters] = useState<JsonObject>({});
  const [device, setDevice] = useState(false); const [tried, setTried] = useState(false);
  const ids = asArray(base.contracts).filter(isObject).map(row => str(row.contract_id));
  const entry = types.find(item => item.key === typeKey);
  const id = identifier.trim() || (entry ? uniqueName(entry.type_id, ids) : '');
  const refs = refOptions(base, types, id); const reference = nameOfReference(base);
  const fits = (schema: FieldSchema | undefined) => refs.filter(ref => !schema || !ref.schema || fieldCompatible(ref.schema, schema));
  const sources = asArray(base.sources).filter(isObject);
  const chosenRef = refs.find(ref => ref.value === source);
  // A single answer from one source: only templates whose required inputs this source can fill.
  const matching = source ? templates.filter(item => { const required = item.inputs.filter(input => input.required); return required.length === 1 && !!chosenRef && (!required[0]!.schema || !chosenRef.schema || fieldCompatible(chosenRef.schema, required[0]!.schema)); }) : [];
  const required = entry?.inputs.filter(input => input.required) ?? []; const optional = entry?.inputs.filter(input => !input.required) ?? [];
  const bound: Record<string, string> = { ...(source && required[0] ? { [required[0].name]: source } : {}), ...inputs };
  const contract: JsonObject = { contract_id: id, display_name: name.trim() || (entry ? nameOfTemplate(entry) : ''), type_id: entry?.type_id ?? '', type_version: entry?.type_version ?? 1, enabled: true, inputs: Object.entries(bound).filter(([, ref]) => ref).map(([key, ref]) => ({ name: key, ref })), parameters };
  const unset = missingParameters(entry?.parameterSchema ?? {}, parameters);
  const missing = required.filter(input => !bound[input.name]);
  const idError = identifier && (!validIdentifier(id) || ids.includes(id));
  const dirty = !!(source || name || identifier || Object.keys(inputs).length || Object.keys(parameters).length);
  const guard = useEditorGuard(dirty, () => void navigate(preset ? '/contracts/new/template' : '/contracts/new'), false, () => undefined);
  const { review, dialog } = useSave(() => { guard.finish(); void navigate(`/contracts/view/${encodeURIComponent(id)}`, { replace: true }); });
  const check = () => {
    setTried(true);
    if (!entry || missing.length || idError || unset.length) return;
    const object = { kind: 'contract' as const, id }; const config = setAt(base, '/contracts', [...asArray(base.contracts), contract]);
    const asked = askContract(contract, { config, live: null, now: Date.now() });
    review({ base, config, title: t('ux.save.create.contract'), editorial: { object, category: editorial.item({ kind: 'template', id: entry.type_id }).category, room: NO_ROOM, expected_editorial_version: editorial.item(object).editorial_version },
      lines: [{ label: asked.title, text: t('ux.new.isNew', { sources: asArray(contract.inputs).map(input => reference(str(asObject(input).ref))).join(', ') || t('ux.new.noSource') }) }] });
  };
  if (pending) return <Card><Spinner /></Card>;
  const choose = (input: TypeEntry['inputs'][number]) => <Field key={input.name} label={t('ux.new.choose', { name: fieldLabel(input.name) })} errors={tried && input.required && !bound[input.name] ? [{ code: 'missing', message: t('ux.new.missing') }] : []}>{props => <Select {...props} value={bound[input.name] ?? ''} onChange={event => setInputs({ ...inputs, [input.name]: event.target.value })}><option value="">{t(input.required ? 'ux.new.pick' : 'ux.new.pickNone')}</option>{fits(input.schema).map(ref => <option key={ref.value} value={ref.value}>{reference(ref.value)}</option>)}</Select>}</Field>;
  return <>
    <BackLink to={preset ? '/contracts/new/template' : '/contracts/new'}>{t(preset ? 'ux.new.template.title' : 'ux.contracts.new')}</BackLink>
    <PageHead title={t('ux.new.form.title')} sub={entry && preset ? required.length ? t('ux.new.form.needs', { question: titleOf(entry), names: required.map(input => fieldLabel(input.name)).join(', ') }) : titleOf(entry) : t('ux.new.form.sub')} />
    <Card className="max-w-2xl">
      {!preset && <>
        <Field label={t('ux.new.chooseSource')} errors={tried && !source ? [{ code: 'missing', message: t('ux.new.missing') }] : []}>{props => <Select {...props} value={source} onChange={event => { setSource(event.target.value); setTypeKey(''); setInputs({}); }}><option value="">{t('ux.new.pick')}</option>{sources.map(row => <option key={str(row.source_id)} value={str(row.source_id)}>{reference(str(row.source_id))}</option>)}</Select>}</Field>
        {source && (matching.length ? <Field label={t('ux.new.chooseQuestion')} errors={tried && !entry ? [{ code: 'missing', message: t('ux.new.missing') }] : []}>{props => <Select {...props} value={typeKey} onChange={event => { setTypeKey(event.target.value); setInputs({}); setParameters({}); }}><option value="">{t('ux.new.pick')}</option>{matching.map(item => <option key={item.key} value={item.key}>{titleOf(item)}</option>)}</Select>}</Field> : <p className="text-warn">{t('ux.new.noQuestion')}</p>)}
      </>}
      {preset && required.map(choose)}
      <div><TextButton onClick={() => setDevice(true)}>{t('ux.new.findDevice')}</TextButton></div>
      <Field label={t('ux.new.name')}>{props => <Input {...props} maxLength={128} value={name} onChange={event => setName(event.target.value)} />}</Field>
      {entry && Object.keys(asObject(entry.parameterSchema?.properties)).length > 0 && <Section title={t('ux.new.parameters')}><ContractParameters plain entry={entry} value={parameters} pointer={`/contracts/${ids.length}/parameters`} onChange={setParameters} />{tried && unset.length > 0 && <p role="alert" className="text-sm text-bad">{t('ux.new.missingParameter', { name: unset.join(', ') })}</p>}</Section>}
      <Collapsible title={t('ux.new.more')}><div className="grid gap-4">
        {optional.map(choose)}
        <Field label={t('ux.new.identifier')} hint={ID_HINT} errors={idError ? [{ code: 'identity', message: ids.includes(id) ? t('identity.error.taken') : t('identity.error.invalid') }] : []}>{props => <Input {...props} maxLength={ID_LIMIT} value={identifier} placeholder={id} onChange={event => setIdentifier(event.target.value)} />}</Field>
      </div></Collapsible>
      <Actions><Button onClick={() => guard.requestClose()}>{t('common.cancel')}</Button><Button variant="primary" onClick={check}>{t('ux.new.check')}</Button></Actions>
    </Card>
    {dialog}{guard.confirmation}
    <DeviceWizard open={device} onOpenChange={setDevice} title={t('ux.new.findDevice')} contract="new" onAdded={result => { guard.finish(); if (result.contractId) void navigate(`/contracts/view/${encodeURIComponent(result.contractId)}`); }} />
  </>;
}
