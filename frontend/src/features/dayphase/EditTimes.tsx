import { useDeferredValue, useId, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { formatNumber, parseNumber, validateAll, type FieldErrors } from '@/components/field/model';
import { StateCard } from '@/components/StateCard';
import { Actions, BackLink, Card, Grid, PageHead, Pill, Section, Stack, TextButton } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/dialog';
import { Input } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { DayBar, DayLegend, PhasePicker } from './DayBar';
import { phaseName } from './names';
import { dayName } from './dates';
import { FORMS, draftKey, draftStore, numbers, phaseOf, standardWeights, useDraft, weightFields, weightName, type Form, type Weights } from './model';
import { useDayContract, useDayPlan } from './useDay';

/** The day on which a form applies completely, so every input is visible at once. */
export const FORM_DAY: Record<Form, string> = { summer: '06-21', transition: '03-21', winter: '12-21' };
const seasonForm = (season: number): Form => season > 0.5 ? 'summer' : season < -0.5 ? 'winter' : 'transition';

/** The saved weights in full, with the standard where nothing was changed. */
export function useWeights() {
  const contract = useDayContract();
  const plan = useDayPlan('', contract.saved, { enabled: !contract.loading });
  const draft = useDraft();
  const standard = useMemo(() => plan.data?.available ? standardWeights(plan.data.standard) : null, [plan.data]);
  const saved = useMemo<Weights | null>(() => standard && { ...standard, ...Object.fromEntries(Object.entries(contract.saved).map(([name, value]) => [name, formatNumber(value)])) }, [standard, contract.saved]);
  const values = draft.values ?? saved;
  const errors: FieldErrors = standard && values ? validateAll(FORMS.flatMap(form => weightFields(form, standard)), values) : {};
  return { contract, plan, standard, saved, values, errors, invalid: Object.keys(errors).length > 0, dirty: !!saved && !!values && draftKey(values) !== draftKey(saved), checked: draft.checked && values && draft.checked.key === draftKey(values) ? draft.checked.report : null };
}

/** The bar above the masks: it follows every valid input immediately. */
function Preview({ form, values, invalid }: { form: Form; values: Weights; invalid: boolean }) {
  const day = [new Date().getFullYear(), FORM_DAY[form]].join('-');
  const valid = useRef(values);
  if (!invalid) valid.current = values;
  const shown = useDeferredValue(valid.current);
  const plan = useDayPlan(day, numbers(shown), { keep: true });
  const [chosen, setChosen] = useState(0);
  const data = plan.data?.available ? plan.data : undefined;
  return <Section title={t('ux.edit.preview', { day: dayName(day) })}><Card>
    {data ? <><DayBar plan={data} selected={chosen} onSelect={setChosen} /><DayLegend /><PhasePicker plan={data} selected={chosen} onSelect={setChosen} /></> : plan.error ? <p role="alert" className="text-bad">{describeError(plan.error)}</p> : <Spinner />}
    <p className="ux-small" role="status">{t(invalid ? 'ux.edit.previewInvalid' : 'ux.edit.previewHint')}</p>
  </Card></Section>;
}

function WeightRow({ name, phase, value, standard, share, error, onChange }: { name: string; phase: string; value: string; standard: string; share: string; error?: string; onChange: (value: string) => void }) {
  const id = useId();
  return <div data-field={name}>
    <label className="flex items-center gap-2.5">
      <span className="min-w-0 flex-1">{phaseName(phase)}<span id={`${id}-standard`} className="ux-small">{t('ux.edit.standard', { value: standard })}</span></span>
      <Input aria-label={t('ux.edit.parts', { phase: phaseName(phase) })} aria-describedby={`${id}-standard${error ? ` ${id}-error` : ''}`} aria-invalid={error ? true : undefined} inputMode="decimal" value={value} onChange={event => onChange(event.target.value)} className="w-[76px] shrink-0" />
      <b className="w-[66px] shrink-0 text-right font-semibold tabular-nums">{share}</b>
    </label>
    {error && <p id={`${id}-error`} role="alert" className="mt-1 text-sm text-bad">{error}</p>}
  </div>;
}

export function EditTimes() {
  const { contract, plan, standard, saved, values, errors, invalid, dirty, checked } = useWeights();
  const navigate = useNavigate();
  const [picked, setPicked] = useState<Form | null>(null);
  const [restore, setRestore] = useState(false);
  const [discard, setDiscard] = useState(false);
  const page = useRef<HTMLDivElement>(null);
  const head = <><BackLink to="/day-phase">{t('ux.day.card')}</BackLink><PageHead title={t('nav.editTimes')} sub={t('ux.edit.intro')} /></>;
  if (contract.loading || plan.isPending) return <>{head}<Card><Spinner /></Card></>;
  if (plan.error) return <>{head}<Notice tone="bad">{describeError(plan.error)}</Notice></>;
  if (!plan.data?.available || !standard || !saved || !values) return <>{head}<StateCard title={t('ux.edit.noTime')} text={t('ux.edit.noTime.text')} note={t('ux.edit.noTime.note', { why: t('dayphase.noSite') })} blocked={{ label: t('ux.save.locked.action'), reason: t('ux.edit.noTime.reason') }}><Button variant="primary" onClick={() => void plan.refetch()}>{t('ux.edit.noTime.again')}</Button></StateCard></>;
  const form = picked ?? seasonForm(plan.data.season ?? 0);
  const rows = Array.from({ length: 12 }, (_, index) => ({ index, name: weightName(form, index), ...phaseOf(form, index) }));
  const total = (daytime: boolean) => rows.filter(row => row.daytime === daytime).reduce((sum, row) => sum + Math.max(0, parseNumber(values[row.name]!) ?? 0), 0);
  const share = (row: typeof rows[number]) => { const own = parseNumber(values[row.name]!) ?? 0; const sum = total(row.daytime); return own > 0 && sum > 0 ? `${formatNumber(Math.round(own * 1000 / sum) / 10)} %` : t('ux.edit.missing'); };
  const elsewhere = Object.keys(errors).find(name => !name.startsWith(`${form}_`));
  const mask = (daytime: boolean) => <Section title={t(daytime ? 'ux.edit.day' : 'ux.edit.night')}><Card className="space-y-3.5">
    {rows.filter(row => row.daytime === daytime).map(row => <WeightRow key={row.name} name={row.name} phase={row.phase} value={values[row.name]!} standard={standard[row.name]!} share={share(row)} error={errors[row.name]?.[0]?.message} onChange={value => draftStore.set({ ...values, [row.name]: value })} />)}
  </Card></Section>;
  const check = () => {
    const wrong = Object.keys(errors)[0];
    if (!wrong) { void navigate('/day-phase/year'); return; }
    setPicked(wrong.split('_')[0] as Form);
    requestAnimationFrame(() => page.current?.querySelector<HTMLElement>(`[data-field="${wrong}"] input`)?.focus());
  };
  return <div ref={page}>{head}<Stack>
    <div role="group" aria-label={t('dayphase.forms')} className="ux-actions">{FORMS.map(entry => <Pill key={entry} pressed={form === entry} onClick={() => setPicked(entry)}>{t(`dayphase.form.${entry}`)}</Pill>)}</div>
    <Preview form={form} values={values} invalid={invalid} />
    {elsewhere && <Notice tone="warn">{t('dayphase.otherErrors')}</Notice>}
    <Grid>{mask(true)}{mask(false)}</Grid>
    {!contract.id && <Notice tone="warn">{t('dayphase.noContract')} <Link className="underline" to="/contracts/list/all?new=1">{t('ux.day.unknown.create')}</Link></Notice>}
    {dirty && !invalid && <p className="ux-small" role="status">{checked ? t(checked.ok ? 'dayphase.checked' : 'dayphase.saveBlocked', { year: checked.year }) : t('dayphase.needsCheck')}</p>}
    <Actions>
      <Button onClick={() => setRestore(true)}>{t('dayphase.restore')}</Button>
      <Button variant="primary" onClick={check}>{t('dayphase.checkYear')}</Button>
      {dirty && <TextButton className="ml-2" onClick={() => setDiscard(true)}>{t('dayphase.discard')}</TextButton>}
    </Actions>
    <ConfirmDialog open={restore} onOpenChange={setRestore} title={t('ux.edit.restore.title')} description={t('ux.edit.restore.text')} confirmLabel={t('ux.edit.restore.confirm')} onConfirm={() => { draftStore.set({ ...standard }); setRestore(false); }} />
    <ConfirmDialog open={discard} onOpenChange={setDiscard} title={t('dayphase.discard.title')} description={t('dayphase.discard.text')} confirmLabel={t('dayphase.discard')} tone="danger" onConfirm={() => { draftStore.reset(); setDiscard(false); }} />
  </Stack></div>;
}
