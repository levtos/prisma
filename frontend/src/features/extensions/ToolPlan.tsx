import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Actions, BackLink, Card, Grid, Hero, PageHead, ButtonLink, Row, Rows, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Notice, Spinner } from '@/components/ui/layout';
import { Mask } from '@/components/field/mask';
import { fieldFromSpec, initialValues, typedValue, validateAll, type FieldErrors, type FieldModel, type FieldValues } from '@/components/field/model';
import { extensions } from '@/features/changes/library';
import { t } from '@/i18n';
import { uuid } from '@/lib/uuid';
import { affectedCount, contractName, EffectsView, gapLines } from './EffectsView';
import { refusalText, type Form, type Plan } from './server';
import { exampleAnswer } from './ToolEditor';
import { useUsable, usableChoices } from './usable';
import type { Binding, ToolFile } from './useToolFile';

/** What would change. Looking creates no decision; only "Zur Entscheidung" does. */
function usePlan(file: ToolFile, bindings = file.bindings) {
  const body = { ...file.request(), ...(bindings && { bindings }) };
  return useQuery({ queryKey: ['extensions', 'plan', JSON.stringify(body)], queryFn: () => extensions<Plan>('preview', body), retry: false, staleTime: Infinity, refetchOnWindowFocus: false, gcTime: 0 });
}

const named = (file: ToolFile, plan: Plan, id: string) => plan.names?.[id] ?? file.overview.data?.contracts.find(row => row.id === id)?.name ?? contractName(plan, id);

export function ToolEffects({ file }: { file: ToolFile }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const plan = usePlan(file);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const form = file.document as unknown as Form & { version: number };
  const stage = async () => {
    setBusy(true); setError('');
    try {
      const card = await extensions<{ pending_id: string }>('stage', { ...file.request(), ...(file.bindings && { bindings: file.bindings }) });
      await client.invalidateQueries({ queryKey: ['extensions', 'list'] });
      file.fields.reset();
      // The draft guard lets go on the next render.
      requestAnimationFrame(() => void navigate(`/changes/waiting/${card.pending_id}`));
    } catch (failure) { setError(refusalText(failure)); }
    finally { setBusy(false); }
  };
  return <>
    <BackLink to={file.route}>{form.text.name}</BackLink>
    <PageHead title={t('ux.tools.effects.title')} sub={plan.data && !plan.data.effects.affected.length && file.kind === 'draft' ? t('ux.tools.effects.new') : t('ux.tools.edition', { name: form.text.name, version: form.version })} />
    {plan.isError ? <Notice tone="bad">{refusalText(plan.error)}</Notice> : !plan.data ? <Spinner />
      : <EffectsView plan={plan.data} now={<Rows><Row title={t('ux.tools.effects.sample')} sub={exampleAnswer(file.document!) ?? form.text.name} to={`${file.route}/try`} /></Rows>} aside={<Rows>
        <Row title={t('ux.tools.effects.switch')} to={`${file.route}/switch`} />
        <Row title={t('ux.tools.edit.others')} to={`${file.route}/chain`} />
      </Rows>}>
        {error && <Notice tone="bad">{error}</Notice>}
        <Actions><Button variant="primary" disabled={busy} onClick={() => void stage()}>{t('ux.tools.effects.decide')}</Button></Actions>
      </EffectsView>}
  </>;
}

const NAME = 'name';

/** A new contract of this blueprint: a name, its sources and its settings. */
function useNewContract(plan: Plan | undefined, wanted: boolean) {
  const [values, setValues] = useState<FieldValues>({});
  const [errors, setErrors] = useState<FieldErrors>({});
  const [focus, setFocus] = useState(0);
  const usable = useUsable(wanted);
  const rows = usable.data?.rows ?? [];
  const fields: FieldModel[] = !wanted || !plan ? [] : [
    { name: NAME, kind: 'text', label: t('extensions.name.label'), help: t('extensions.name.help'), required: true },
    ...Object.entries(plan.form.inputs).map(([key, spec]) => fieldFromSpec('input.' + key, spec, { kind: 'choice', choices: usableChoices(rows, spec.type), required: spec.required !== false })),
    ...Object.entries(plan.form.settings).map(([key, spec]) => fieldFromSpec('setting.' + key, spec)),
  ];
  const all = { ...initialValues(fields), ...values };
  /** The binding to add, `null` if something is missing. */
  const binding = (): Binding | null => {
    const found = validateAll(fields, all);
    setErrors(found);
    if (Object.keys(found).length) { setFocus(current => current + 1); return null; }
    const part = (prefix: string) => fields.filter(field => field.name.startsWith(prefix));
    return {
      contract_id: 'user.' + uuid(), name: String(all[NAME]).trim(),
      inputs: Object.fromEntries(part('input.').filter(field => all[field.name]).map(field => [field.name.slice(6), String(all[field.name])])),
      settings: Object.fromEntries(part('setting.').flatMap(field => { const value = typedValue(field, all[field.name]); return value === undefined ? [] : [[field.name.slice(8), value]]; })),
    };
  };
  const mask = usable.isError ? <Notice tone="bad">{refusalText(usable.error)}</Notice> : usable.isPending ? <Spinner /> : <Mask fields={fields} values={all} errors={errors} focusErrorToken={focus} onChange={(name, value) => { setValues(current => ({ ...current, [name]: value })); setErrors(current => { const next = { ...current }; delete next[name]; return next; }); }} />;
  return { binding, mask };
}

export function ToolSwitch({ file }: { file: ToolFile }) {
  const navigate = useNavigate();
  const form = file.document as unknown as Form;
  const known = usePlan(file, []);
  const users = (known.data as (Plan & { users?: Binding[] }) | undefined)?.users ?? [];
  const [chosen, setChosen] = useState<string[]>([]);
  const [adding, setAdding] = useState(false);
  const fresh = useNewContract(known.data, adding);
  const contracts = file.overview.data?.contracts ?? [];
  const review = () => {
    const added = adding ? fresh.binding() : undefined;
    if (added === null) return;
    file.setBindings([...users.filter(row => chosen.includes(row.contract_id)), ...(added ? [added] : [])]);
    void navigate(`${file.route}/effects`);
  };
  return <>
    <BackLink to={file.route}>{form.text.name}</BackLink>
    <PageHead title={t('ux.tools.switch.title')} sub={t('ux.tools.switch.sub')} />
    {known.isError ? <Notice tone="bad">{refusalText(known.error)}</Notice> : !known.data ? <Spinner />
      : <Grid>
        <Stack>
          <Card>
            {users.length === 0 && <p>{t('ux.tools.switch.none')}</p>}
            {users.map(row => { const contract = contracts.find(item => item.id === row.contract_id); return <label key={row.contract_id} className="flex min-h-11 items-center gap-3">
              <input type="checkbox" className="size-5" checked={chosen.includes(row.contract_id)} onChange={event => setChosen(event.target.checked ? [...chosen, row.contract_id] : chosen.filter(id => id !== row.contract_id))} />
              <span>{contract ? t('ux.tools.switch.user', { name: contract.name, version: contract.version }) : named(file, known.data!, row.contract_id)}</span>
            </label>; })}
            {!file.isTool && <label className="flex min-h-11 items-center gap-3">
              <input type="checkbox" className="size-5" checked={adding} onChange={event => setAdding(event.target.checked)} />
              <span>{t('ux.tools.switch.add')}</span>
            </label>}
            {adding && fresh.mask}
            <Actions><Button variant="primary" disabled={!chosen.length && !adding} onClick={review}>{t('ux.tools.switch.check')}</Button></Actions>
          </Card>
        </Stack>
        <Stack>
          <Rows>
            <Row title={t('ux.tools.switch.depends')} to={`${file.route}/chain`} />
            <Row title={t('ux.tools.switch.past')} to={`${file.route}/effects`} />
          </Rows>
        </Stack>
      </Grid>}
  </>;
}

export function ToolChain({ file }: { file: ToolFile }) {
  const plan = usePlan(file);
  const form = file.document as unknown as Form;
  const data = plan.data;
  const direct = data?.effects.selected ?? [];
  const others = (data?.effects.affected ?? []).filter(id => !direct.includes(id));
  const names = (ids: string[]) => ids.map(id => named(file, data!, id)).join(', ');
  return <>
    <BackLink to={file.route}>{form.text.name}</BackLink>
    <PageHead title={t('ux.tools.chain.title')} sub={t('ux.tools.chain.sub')} />
    {plan.isError ? <Notice tone="bad">{refusalText(plan.error)}</Notice> : !data ? <Spinner />
      : <Grid>
        <Stack>
          <Card>
            {data.effects.affected.length === 0 ? <Hero as="h2" sub={t('ux.decide.unused')}>{affectedCount(0)}</Hero>
              : <Hero as="h2" sub={others.length ? t('ux.tools.chain.others') : t('ux.tools.chain.noOthers')}>{[names(direct), ...(others.length ? [names(others)] : [])].filter(Boolean).join(' → ')}</Hero>}
            {gapLines(data).map(line => <p key={line} className="text-warn">{line}</p>)}
            {data.verdict === 'incomplete' && <Actions><ButtonLink primary to={`${file.route}/effects`}>{t('ux.tools.chain.gap')}</ButtonLink></Actions>}
          </Card>
        </Stack>
        <Stack>
          <Rows>
            <Row title={t('ux.tools.chain.affected')} sub={data.effects.affected.length ? names(data.effects.affected) : t('ux.decide.readersNone')} />
            {(data.effects.tools ?? []).length > 0 && <Row title={t('ux.tools.chain.tools')} sub={data.effects.tools!.map(row => row.name ?? row.target).join(', ')} />}
            <Row title={t('ux.tools.switch.past')} to={`${file.route}/effects`} />
          </Rows>
        </Stack>
      </Grid>}
  </>;
}
