import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import { Actions, Card, PageHead } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Collapsible } from '@/components/ui/controls';
import { Field, Input } from '@/components/ui/form';
import { useEditorBase } from '@/features/authoring/DraftEditor';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { asObject, str } from '@/features/authoring/model';
import { patchObject } from '@/features/authoring/ObjectActions';
import { useSave } from '@/features/authoring/useSave';
import { definitionOf } from '@/features/ask/why';
import { fieldLabel } from '@/i18n/codes';
import { t } from '@/i18n';
import { asArray } from '@/features/authoring/model';
import { formatNumber } from '@/lib/format';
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

export function LimitsPage({ detail }: { detail: Detail }) {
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
      {!pairs.length ? <p>{t('ux.limits.none')}</p> : <>
        {pair(pairs[0]!)}<p className="ux-small">{t('ux.limits.help')}</p>
        {pairs.length > 1 && <Collapsible title={t('ux.limits.more')} defaultOpen={pairs.slice(1).some(index => errors[`lower_${index}`] || errors[`upper_${index}`])}><div className="grid gap-5">{pairs.slice(1).map((index, position) => <div key={index} className="grid gap-2">
          <h3 className="ux-h3">{t('ux.limits.pair', { from: fieldLabel(classes[position + 1] ?? ''), to: fieldLabel(classes[position + 2] ?? '') })}</h3>{pair(index)}</div>)}</div></Collapsible>}
      </>}
      <Actions><Button onClick={() => guard.requestClose()}>{t('ux.set.cancel')}</Button><Button variant="primary" disabled={failing || !pairs.length} disabledReason={failing ? t('ux.limits.fix') : undefined} onClick={check}>{t('ux.set.check')}</Button></Actions>
    </Card>
    {dialog}{guard.confirmation}
  </>;
}
