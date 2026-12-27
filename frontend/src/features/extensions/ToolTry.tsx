import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Actions, BackLink, Card, Grid, Hero, PageHead, Row, Rows, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Collapsible } from '@/components/ui/controls';
import { Select } from '@/components/ui/form';
import { Notice } from '@/components/ui/layout';
import type { FieldErrors } from '@/components/field/model';
import { extensions } from '@/features/changes/library';
import { t } from '@/i18n';
import { whenText } from '@/lib/when';
import { FieldGroup, focusFirstProblem } from './FieldGroups';
import { answerText, refusalText, type Form, type Plan, type Result } from './server';
import { findProblems, readFormula, reasonText, scope, spoken, trial as trialGroups, usedNames, type Data, type Port } from './structure';
import { stepsOf, type ToolFile } from './useToolFile';

interface Outcome { plan: Plan; result: Result }

/** Try it with your own values; nothing of your day changes. */
export function ToolTry({ file, full }: { file: ToolFile; full?: boolean }) {
  const document = file.document!;
  const form = document as unknown as Form;
  const trial = file.trial;
  const [errors, setErrors] = useState<FieldErrors>({});
  const [outcome, setOutcome] = useState<Outcome>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  if (!trial.value) return null;
  const [inputs, moment] = trialGroups(document, file.schema!, trial.value);
  const groups = full ? [inputs!, moment!] : [inputs!];
  const given = (trial.value.inputs ?? {}) as Data;
  const missing = Object.entries((document.inputs ?? {}) as Record<string, Port>).filter(([name]) => !(name in given));

  const run = async () => {
    const found = findProblems([inputs!, moment!], trial.raw);
    setErrors(found);
    if (Object.keys(found).length) { focusFirstProblem(); return; }
    setBusy(true); setError('');
    const values = trial.value!;
    const settings = Object.fromEntries(Object.entries((values.settings ?? {}) as Data).filter(([, value]) => value !== null && value !== undefined));
    try {
      const plan = await extensions<Plan & { simulation: Result }>('simulate', { ...file.request(), bindings: [], inputs: values.inputs, settings, now: values.now });
      setOutcome({ plan, result: plan.simulation });
    } catch (failure) { setOutcome(undefined); setError(refusalText(failure)); }
    finally { setBusy(false); }
  };

  const next = outcome?.result.next_due;
  const toolOutputs = file.isTool ? outcome?.result.outputs as Result | undefined : undefined;
  const answer = outcome && { ...outcome.result, ...toolOutputs, status: outcome.result.status };
  return <>
    <BackLink to={full ? `${file.route}/try` : file.route}>{full ? t('ux.tools.try.title', { name: form.text.name }) : form.text.name}</BackLink>
    <PageHead title={full ? t('ux.tools.more.title') : t('ux.tools.try.title', { name: form.text.name })} sub={full ? t('ux.tools.more.sub') : t('ux.tools.try.sub')} />
    <Grid className={full ? 'lg:!grid-cols-1' : undefined}>
      <Stack>
        <Card>
          {groups.map(group => <FieldGroup key={group.title} group={group} fields={trial} errors={errors} level={3} />)}
          {full && missing.length > 0 && <Select className="min-h-11" aria-label={t('ux.tools.more.add')} value="" onChange={event => { if (event.target.value) trial.change(['inputs', event.target.value], null); }}>
            <option value="">{t('ux.tools.more.add')}</option>
            {missing.map(([name, port]) => <option key={name} value={name}>{port.label}</option>)}
          </Select>}
          {error && <Notice tone="bad">{error}</Notice>}
          <Actions><Button variant="primary" disabled={busy} onClick={() => void run()}>{full ? t('ux.tools.more.check') : t('ux.tools.try.run', { name: form.text.name })}</Button></Actions>
        </Card>
      </Stack>
      <Stack>
        {outcome && <Card aria-live="polite">
          <Hero as="h2" sub={outcome.result.status !== 'valid' ? t('ux.tools.try.noAnswer', { reason: reasonText(outcome.result.reason) }) : typeof next === 'string' ? t('ux.tools.try.next', { when: whenText(next, Date.now()) }) : t('ux.tools.try.sample')}>{answerText(outcome.plan.form, answer)}</Hero>
          <TextLink to={`${file.route}/why`}>{t('ux.tools.try.why')}</TextLink>
        </Card>}
        {!full && <Rows>
          <Row title={t('ux.tools.real.title')} sub={t('ux.tools.real.row')} to={`${file.route}/real`} />
          <Row title={t('ux.tools.effects.title')} to={`${file.route}/effects`} />
          <Row title={t('ux.tools.more.title')} sub={t('ux.tools.try.moreSub')} to={`${file.route}/more`} />
        </Rows>}
      </Stack>
    </Grid>
  </>;
}

interface Explained { name: string; form: Form; trace: { result?: Result }; answer: unknown }

/** How an answer comes about: the steps of the file, and what your contracts answer now. */
export function ToolWhy({ file }: { file: ToolFile }) {
  const document = file.document!;
  const form = document as unknown as Form & { version: number };
  const names = scope(document);
  const own = stepsOf(document);
  const tool = (ref: string) => file.context.tools.find(row => row.value === ref)?.label ?? spoken(ref.split('@')[0]!);
  const steps = Object.entries(own).map(([name, step]) => {
    const title = names.get(name) ?? spoken(name);
    if (typeof step.use === 'string') return { name, title, sub: t('ux.tools.why.tool', { name: tool(step.use) }) };
    const formula = String(step.expr ?? '');
    const used = usedNames(formula, names);
    return { name, title, sub: used.length ? t('ux.tools.why.from', { names: used.join(', ') }) : t('ux.tools.why.fixed'), formula: readFormula(formula, names) };
  });
  const formulas = steps.filter(step => step.formula);
  const refs = [...new Set(Object.values(own).map(step => step.use).filter((use): use is string => typeof use === 'string'))];
  const users = file.kind === 'file' ? (file.overview.data?.contracts ?? []).filter(row => file.isTool ? row.tools?.includes(file.key.replace(/^tool:/, '')) : row.target === file.key) : [];
  const [asked, setAsked] = useState<string>();
  const explained = useQuery({ queryKey: ['extensions', 'explain', asked], queryFn: () => extensions<Explained>('explain', { target: asked }), enabled: !!asked, retry: false });

  return <>
    <BackLink to={`${file.route}/try`}>{t('ux.tools.try.title', { name: form.text.name })}</BackLink>
    <PageHead title={t('ux.tools.why.title')} sub={t('ux.tools.why.sub')} />
    <Grid>
      <Stack>
        {steps.length ? <Rows>{steps.map(step => <Row key={step.name} title={step.title} sub={step.sub} />)}</Rows>
          : <Card><p>{form.text.name}</p><p className="ux-small">{(document.text as { description: string }).description}</p></Card>}
        {users.length > 0 && <Rows>{users.map(row => <Row key={row.id} title={t('ux.tools.why.contract', { name: row.name })} onClick={() => setAsked(row.id)}
          sub={asked === row.id && explained.data ? explained.data.trace.result ? answerText(explained.data.form, explained.data.trace.result) : explained.data.form.text.unavailable
            : asked === row.id && explained.isError ? refusalText(explained.error) : t('ux.tools.why.ask')} />)}</Rows>}
        {formulas.length > 0 && <Collapsible title={t('ux.tools.why.experts')}>
          {formulas.map(step => <p key={step.name} className="[overflow-wrap:anywhere]"><span className="block font-medium">{step.title}</span><code>{step.formula}</code></p>)}
        </Collapsible>}
      </Stack>
      <Stack>
        <Rows>
          <Row title={t('ux.tools.edition', { name: form.text.name, version: form.version })} to={file.route} />
          {refs.map(ref => <Row key={ref} title={tool(ref)} to={`/tools/file/${encodeURIComponent(`tool:${ref}`)}`} />)}
        </Rows>
      </Stack>
    </Grid>
  </>;
}
