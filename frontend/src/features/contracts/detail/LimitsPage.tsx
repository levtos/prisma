import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import { Actions, ButtonLink, Card, PageHead } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Collapsible } from '@/components/ui/controls';
import { Field, Input } from '@/components/ui/form';
import { useEditorBase } from '@/features/authoring/DraftEditor';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { asArray, asObject, str } from '@/features/authoring/model';
import { patchObject } from '@/features/authoring/ObjectActions';
import { useSave } from '@/features/authoring/useSave';
import { definitionOf } from '@/features/ask/why';
import { fieldLabel } from '@/i18n/codes';
import { t } from '@/i18n';
import { formatNumber } from '@/lib/format';
import type { Issue } from '@/lib/api';
import { deepEqual, isObject, join, type JsonObject } from '@/lib/json';
import { stateWord } from '@/lib/valueText';
import { invalidDurations } from '@/components/SecondsField';
import { IssuesProvider } from '@/features/authoring/issues';
import { definitionHref } from '@/features/authoring/ObjectReadLinks';
import { typeName } from '@/features/ask/shipped';
import { sentence } from '@/features/ask/words';
import { ContractParameters } from '../ContractParameters';
import { detailHref, type Detail } from './useDetail';

type Values = Record<string, string>;
const number = (text: string | undefined) => text?.trim() ? Number(text.replace(',', '.')) : NaN;
/** Each pair is one border with room to breathe: below the inner limit it counts as near, above the outer one as far. */
export function limitErrors(values: Values, pairs: number[]): Values {
  const errors: Values = {};
  for (const [index, pair] of pairs.entries()) {
    const inner = number(values[`lower_${pair}`]); const outer = number(values[`upper_${pair}`]); const before = number(values[`upper_${pairs[index - 1]}`]);
    for (const [name, value] of [[`lower_${pair}`, inner], [`upper_${pair}`, outer]] as const) if (!Number.isFinite(value)) errors[name] = t('ux.limits.missing'); else if (value < 0) errors[name] = t('ux.limits.negative');
    if (errors[`lower_${pair}`] || errors[`upper_${pair}`]) continue;
    if (inner > outer) errors[`lower_${pair}`] = errors[`upper_${pair}`] = t('ux.limits.inner.tooBig', { max: formatNumber(outer) });
    else if (index > 0 && inner <= before) errors[`lower_${pair}`] = t('ux.limits.next.tooSmall', { min: formatNumber(before) });
  }
  return errors;
}

/** The values of a contract that are changed here. The day phase and the wake plan have pages of their own. */
export const valuesOf = (detail: Detail) => /^(day\.phase|sleep\.flow)$/.test(str(detail.contract.type_id)) ? [] : Object.keys(asObject(detail.entry?.parameterSchema?.properties));
/** Every contract shows all its values here: name, unit and what is allowed (#346). */
export function LimitsPage({ detail }: { detail: Detail }) {
  const names = valuesOf(detail);
  if (names.length && names.every(name => /^(lower|upper)_\d+$/.test(name)) && detail.asked.typeId === 'presence.distance_band') return <DistanceLimits detail={detail} />;
  return names.length ? <ContractValues detail={detail} /> : <FixedValues detail={detail} />;
}

/** Nothing to set on the contract: say where its values come from, and lead there. */
function FixedValues({ detail }: { detail: Detail }) {
  const { type_id: type, type_version: version } = detail.contract; const own = type === 'day.phase' ? '/day-phase/edit' : type === 'sleep.flow' ? detailHref(detail.id, undefined, '?tab=config') : null;
  return <><PageHead title={t('ux.values.title')} />
    <Card className="max-w-2xl"><p>{t(own ? 'ux.values.elsewhere' : 'ux.values.fixed', { name: typeName(str(type), detail.entry?.displayName ?? '') || detail.asked.name })}</p>
      <Actions><ButtonLink primary to={own ?? definitionHref(str(type), Number(version))}>{t(own ? 'ux.values.goto' : 'a2.parameters.openRule')}</ButtonLink></Actions></Card></>;
}

export interface Pair { low: string; high: string; comparison: string }
/** Two values that belong together, by the rule of the template: each value counts for one pair only. */
export function pairsOf(definition: JsonObject): Pair[] {
  const used = new Set<string>();
  return asArray(definition.parameter_relations).filter(isObject).flatMap(row => {
    const [low, high, comparison] = [str(row.left), str(row.right), str(row.comparison)];
    if (!/^(lt|le)$/.test(comparison) || used.has(low) || used.has(high)) return [];
    used.add(low).add(high); return [{ low, high, comparison }];
  });
}
/** The two answers a switching rule knows, when the template has just one such rule. */
function answersOfRule(definition: JsonObject): [string, string] | null {
  const found: string[][] = []; const visit = (value: unknown) => { if (Array.isArray(value)) value.forEach(visit); else if (isObject(value)) { if (value.op === 'bucket') found.push(asArray(value.classes).map(item => str(item))); Object.values(value).forEach(visit); } };
  visit(definition.outputs); const [only] = found;
  return found.length === 1 && only?.length === 2 ? [only[0]!, only[1]!] : null;
}
const word = (value: string) => stateWord(value) ?? fieldLabel(value);
/** "Dunkel unter 300 lx, hell ab 500 lx." for every pair whose values fit. */
export function pairHints(definition: JsonObject, properties: JsonObject, values: JsonObject): Record<string, string> {
  const answers = answersOfRule(definition);
  return Object.fromEntries(pairsOf(definition).flatMap(({ low, high }) => {
    const [from, to] = [values[low], values[high]]; const spec = asObject(properties[high]); const unit = str(spec.unit) || (/^power_/.test(high) ? 'W' : '');
    if (typeof from !== 'number' || typeof to !== 'number' || from >= to || !answers) return [];
    const say = (value: number) => unit ? `${formatNumber(value)} ${unit}` : formatNumber(value);
    return [[high, sentence(t('ux.values.pair', { below: word(answers[0]).toLocaleLowerCase('de'), above: word(answers[1]).toLocaleLowerCase('de'), low: say(from), high: say(to) }))]];
  }));
}
/** What would be refused on saving, said at the field while it is typed. */
export function valueIssues(definition: JsonObject, properties: JsonObject, values: JsonObject, at: string): Issue[] {
  const issues: Issue[] = [];
  for (const [name, raw] of Object.entries(properties)) {
    const spec = asObject(raw); const value = values[name]; const path = join(at, name);
    if (value === undefined || value === null || value === '' || typeof value === 'number' && !Number.isFinite(value)) issues.push({ code: 'parameter.missing', path, message: '' });
    else if (typeof value === 'number' && (typeof spec.minimum === 'number' && value < spec.minimum || typeof spec.maximum === 'number' && value > spec.maximum)) issues.push({ code: 'parameter.less_than', path, message: '' });
  }
  for (const row of asArray(definition.parameter_relations).filter(isObject)) {
    const [left, right, comparison] = [str(row.left), str(row.right), str(row.comparison)]; const [a, b] = [values[left], values[right]];
    if (typeof a !== 'number' || typeof b !== 'number') continue;
    const fits = { lt: a < b, le: a <= b, eq: a === b, ne: a !== b, ge: a >= b, gt: a > b }[comparison] ?? true;
    if (!fits) for (const name of [left, right]) if (!issues.some(issue => issue.path === join(at, name))) issues.push({ code: 'parameter.parameter_relation_failed', path: join(at, name), message: '', parameters: { left, right, comparison } });
  }
  return issues;
}

function ContractValues({ detail }: { detail: Detail }) {
  const navigate = useNavigate(); const [params] = useSearchParams(); const base = useEditorBase(); const back = detailHref(params.get('from') ?? detail.id);
  const index = asArray(base.contracts).findIndex(row => isObject(row) && row.contract_id === detail.id); const at = `/contracts/${index}/parameters`;
  const properties = asObject(detail.entry?.parameterSchema?.properties); const definition = definitionOf(base, detail.contract);
  const saved = asObject(detail.contract.parameters); const [values, setValues] = useState(saved); const dirty = !deepEqual(values, saved);
  const guard = useEditorGuard(dirty, () => void navigate(back), false, () => undefined);
  const { review, dialog } = useSave(() => guard.finish());
  const effective = Object.fromEntries(Object.entries(properties).flatMap(([name, raw]) => { const value = values[name] ?? asObject(raw).default; return value === undefined ? [] : [[name, value]]; }));
  const required = new Set(asArray(detail.entry?.parameterSchema?.required)); const issues = valueIssues(definition, properties, effective, at).filter(issue => issue.code !== 'parameter.missing' || required.has(issue.path.split('/').at(-1)!));
  const config = patchObject(base, 'contracts', 'contract_id', detail.id, { parameters: values });
  return <>
    <PageHead title={t('ux.values.title')} sub={t('ux.contract.named', { name: detail.asked.name })} />
    <Card className="max-w-2xl">
      <IssuesProvider value={issues} config={config}><ContractParameters plain entry={detail.entry} value={values} pointer={at} onChange={setValues} hints={pairHints(definition, properties, effective)} /></IssuesProvider>
      <Actions><Button onClick={() => guard.requestClose()}>{t('ux.set.cancel')}</Button><Button variant="primary" disabled={issues.length > 0} disabledReason={t('ux.limits.fix')} onClick={() => { if (!invalidDurations.size) review({ base, config: dirty ? config : base }); }}>{t('ux.set.check')}</Button></Actions>
    </Card>
    {dialog}{guard.confirmation}
  </>;
}

function DistanceLimits({ detail }: { detail: Detail }) {
  const navigate = useNavigate(); const [params] = useSearchParams(); const base = useEditorBase(); const back = detailHref(params.get('from') ?? detail.id);
  const parameters = asObject(detail.contract.parameters); const names = Object.keys(asObject(detail.entry?.parameterSchema?.properties)).filter(name => /^(lower|upper)_\d+$/.test(name));
  const pairs = [...new Set(names.map(name => Number(name.split('_')[1])))].sort((a, b) => a - b);
  const [saved] = useState<Values>(() => Object.fromEntries(names.map(name => [name, parameters[name] === undefined ? '' : String(parameters[name])])));
  const [values, setValues] = useState(saved); const errors = limitErrors(values, pairs); const dirty = names.some(name => values[name] !== saved[name]);
  const guard = useEditorGuard(dirty, () => void navigate(back), false, () => undefined);
  const { review, dialog } = useSave(() => guard.finish());
  const classes = asArray(asObject(asObject(definitionOf(base, detail.contract).outputs).value).classes).map(item => str(item));
  const pair = (index: number) => <div key={index} className="grid gap-3" role="group">{(['lower', 'upper'] as const).map(side => { const name = `${side}_${index}`; const message = errors[name];
    // The sentence stands once below both marked fields.
    const twice = side === 'lower' && message && message === errors[`upper_${index}`];
    return <Field key={name} label={t(side === 'lower' ? 'ux.limits.inner' : 'ux.limits.outer')} errors={message && !twice ? [{ code: 'limit', message }] : []}>{props => <Input {...props} aria-invalid={!!message} inputMode="decimal" value={values[name] ?? ''} onChange={event => setValues({ ...values, [name]: event.target.value })} />}</Field>; })}</div>;
  const check = () => review({ base, config: dirty ? patchObject(base, 'contracts', 'contract_id', detail.id, { parameters: { ...parameters, ...Object.fromEntries(names.map(name => [name, number(values[name])])) } }) : base });
  const failing = Object.keys(errors).length > 0;
  return <>
    <PageHead title={t('ux.limits.title')} sub={t('ux.limits.sub')} />
    <Card className="max-w-2xl">
      <>
        {pair(pairs[0]!)}<p className="ux-small">{t('ux.limits.help')}</p>
        {pairs.length > 1 && <Collapsible title={t('ux.limits.more')} defaultOpen={pairs.slice(1).some(index => errors[`lower_${index}`] || errors[`upper_${index}`])}><div className="grid gap-5">{pairs.slice(1).map((index, position) => <div key={index} className="grid gap-2">
          <h3 className="ux-h3">{t('ux.limits.pair', { from: fieldLabel(classes[position + 1] ?? ''), to: fieldLabel(classes[position + 2] ?? '') })}</h3>{pair(index)}</div>)}</div></Collapsible>}
      </>
      <Actions><Button onClick={() => guard.requestClose()}>{t('ux.set.cancel')}</Button><Button variant="primary" disabled={failing} disabledReason={failing ? t('ux.limits.fix') : undefined} onClick={check}>{t('ux.set.check')}</Button></Actions>
    </Card>
    {dialog}{guard.confirmation}
  </>;
}
