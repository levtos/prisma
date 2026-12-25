import { useState } from 'react';
import { Actions, BackLink, Card, Grid, Hero, PageHead, Pill, Row, Rows, Section, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Collapsible } from '@/components/ui/controls';
import { Notice, Spinner } from '@/components/ui/layout';
import { Mask } from '@/components/field/mask';
import { fieldFromSpec, initialValues, typedValue, validateAll, type FieldErrors, type FieldModel } from '@/components/field/model';
import { extensions } from '@/features/changes/library';
import { t } from '@/i18n';
import { whenLabel } from '@/lib/when';
import { answerText, refusalText, shownValue, type Form } from './server';
import { reasonText, scope, spoken } from './structure';
import { useUsable, usableChoices } from './usable';
import type { ToolFile } from './useToolFile';

interface Shown { status: string; reason: string | null; outputs: Record<string, unknown> }
interface Tried {
  now: Shown & { at: string; inputs: Record<string, { ref: string; value: unknown; status: string; reason: string | null }>; steps?: Record<string, unknown>; next_due: string | null };
  past: { since: string; until: string; stopped: boolean; shortened: boolean; without_history: string[]; changes: (Shown & { at: string })[] } | null;
}
const DAYS = [0, 1, 3, 7];
const FIRST = 30;

/** Try the file on what your sources and contracts say now, and on what they said on past days. */
export function ToolReal({ file }: { file: ToolFile }) {
  const document = file.document!;
  const form = document as unknown as Form;
  const usable = useUsable();
  const [errors, setErrors] = useState<FieldErrors>({});
  const [focus, setFocus] = useState(0);
  const [days, setDays] = useState(0);
  const [found, setFound] = useState<Tried>();
  const [all, setAll] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const now = Date.now();
  const rows = usable.data?.rows ?? [];
  const inputs = Object.entries(form.inputs);
  const fields: FieldModel[] = [
    ...inputs.map(([key, spec]) => fieldFromSpec(`input.${key}`, spec, { kind: 'choice', choices: usableChoices(rows, spec.type), required: spec.required !== false })),
    ...Object.entries(form.settings).map(([key, spec]) => fieldFromSpec(`setting.${key}`, spec)),
  ];
  const values = { ...initialValues(fields), ...file.real };
  const change = (name: string, value: string | boolean) => { file.setReal(current => ({ ...current, [name]: value })); setErrors(current => { const next = { ...current }; delete next[name]; return next; }); };

  const run = async () => {
    const wrong = validateAll(fields, values);
    setErrors(wrong);
    if (Object.keys(wrong).length) { setFocus(current => current + 1); return; }
    const part = (prefix: string) => fields.filter(field => field.name.startsWith(prefix)).flatMap(field => { const value = typedValue(field, values[field.name]); return value === undefined || value === '' ? [] : [[field.name.slice(prefix.length), value] as const]; });
    setBusy(true); setError(''); setAll(false);
    try { setFound(await extensions<Tried>('trial', { ...file.request(), inputs: Object.fromEntries(part('input.')), settings: Object.fromEntries(part('setting.')), days })); }
    catch (failure) { setFound(undefined); setError(refusalText(failure)); }
    finally { setBusy(false); }
  };

  const nameOf = (ref: string) => fields.flatMap(field => field.choices ?? []).find(choice => choice.value === ref)?.label ?? rows.find(row => row.ref === ref)?.name ?? t('extensions.source');
  const answer = (row: Shown) => answerText(form, { status: row.status, ...row.outputs });
  const why = (row: Shown) => row.status === 'valid' ? undefined : t('ux.tools.try.noAnswer', { reason: reasonText(row.reason) });
  const names = scope(document);
  const steps = Object.entries(found?.now.steps ?? {});
  const past = found?.past; const changes = [...past?.changes ?? []].reverse();
  return <>
    <BackLink to={`${file.route}/try`}>{t('ux.tools.try.title', { name: form.text.name })}</BackLink>
    <PageHead title={t('ux.tools.real.title')} sub={t('ux.tools.real.sub')} />
    {usable.isError ? <Notice tone="bad">{refusalText(usable.error)}</Notice> : !usable.data ? <Spinner /> : <Grid>
      <Stack>
        <Card>
          {inputs.length === 0 && <p>{t('ux.tools.real.noInputs')}</p>}
          <Mask fields={fields} values={values} errors={errors} focusErrorToken={focus} onChange={change} />
          <div role="group" aria-label={t('ux.tools.real.days')} className="mt-4">
            <p className="mb-2 font-medium">{t('ux.tools.real.days')}</p>
            <Actions>{DAYS.map(count => <Pill key={count} pressed={days === count} onClick={() => setDays(count)}>{t(count === 0 ? 'ux.tools.real.onlyNow' : count === 1 ? 'ux.tools.real.oneDay' : 'ux.tools.real.manyDays', { count })}</Pill>)}</Actions>
          </div>
          {error && <Notice tone="bad">{error}</Notice>}
          <Actions><Button variant="primary" disabled={busy} onClick={() => void run()}>{t(busy ? 'ux.tools.real.busy' : 'ux.tools.real.run')}</Button></Actions>
        </Card>
      </Stack>
      <Stack>
        {found && <Section title={t('ux.tools.real.now')} className="space-y-3">
          <Card aria-live="polite">
            <Hero as="h2" sub={why(found.now) ?? (found.now.next_due ? t('ux.tools.real.next', { when: whenLabel(found.now.next_due, now) }) : undefined)}>{answer(found.now)}</Hero>
          </Card>
          {Object.keys(found.now.outputs).length > 0 && <Rows>{Object.entries(found.now.outputs).map(([name, value]) => <Row key={name} title={form.outputs[name]?.label ?? spoken(name)} value={shownValue(value, now, form.outputs[name]?.unit)} />)}</Rows>}
          {Object.keys(found.now.inputs).length > 0 && <Rows>{Object.entries(found.now.inputs).map(([name, row]) => <Row key={name} title={form.inputs[name]?.label ?? spoken(name)} sub={nameOf(row.ref)}
            tone={row.status === 'unknown' ? 'warn' : undefined} value={row.status === 'unknown' ? t('ux.tools.usable.unknown') : shownValue(row.value, now, form.inputs[name]?.unit ?? rows.find(item => item.ref === row.ref)?.unit)} />)}</Rows>}
          {steps.length > 0 && <Card><Collapsible title={t('ux.tools.real.steps')}>
            <dl className="space-y-2">{steps.map(([name, value]) => <div key={name}><dt className="ux-small">{names.get(name) ?? spoken(name)}</dt><dd>{value === null ? t('ux.tools.usable.unknown') : shownValue(value, now)}</dd></div>)}</dl>
          </Collapsible></Card>}
        </Section>}
        {past && <Section title={t('ux.tools.real.past')} className="space-y-3">
          <Card>
            <p>{t(changes.length === 1 ? 'ux.tools.real.changesOne' : 'ux.tools.real.changes', { count: changes.length, since: whenLabel(past.since, now) })}</p>
            {past.shortened && <p className="ux-small">{t('ux.tools.real.shortened')}</p>}
            {past.stopped && <p className="ux-small">{t('ux.tools.real.stopped', { until: whenLabel(past.until, now) })}</p>}
            {past.without_history.length > 0 && <p className="ux-small">{t('ux.tools.real.noHistory', { names: past.without_history.map(nameOf).join(', ') })}</p>}
          </Card>
          <Rows>{changes.slice(0, all ? undefined : FIRST).map((row, index) => <Row key={`${row.at}/${index}`} title={answer(row)} sub={why(row)} value={whenLabel(row.at, now)} />)}</Rows>
          {!all && changes.length > FIRST && <Button onClick={() => setAll(true)}>{t('ux.tools.usable.more', { count: changes.length - FIRST })}</Button>}
        </Section>}
      </Stack>
    </Grid>}
  </>;
}
