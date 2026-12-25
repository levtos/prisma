import { useState } from 'react';
import { BackLink, Card, PageHead, Row, Rows, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Field, Input } from '@/components/ui/form';
import { Collapsible } from '@/components/ui/controls';
import { Spinner } from '@/components/ui/layout';
import { SecondsField } from '@/components/SecondsField';
import { DraftEditor } from '@/features/authoring/DraftEditor';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { LogLimits } from './LogLimits';
import { asObject, emptyRegistry } from '@/features/authoring/model';
import { t } from '@/i18n';
import { deepEqual, type JsonObject } from '@/lib/json';
import { durationText } from '@/lib/duration';

function retentionValues(config: JsonObject | null) {
  const policy = asObject(config?.history_retention);
  return { raw_days: Number(policy.raw_days ?? 7), rollup_days: Number(policy.rollup_days ?? 730), batch_size: Number(policy.batch_size ?? 1000), interval_s: Number(policy.interval_s ?? 3600) };
}

type Retention = ReturnType<typeof retentionValues>;
const SPANS = [['raw_days', 'raw'], ['rollup_days', 'rollup']] as const;

function retentionErrors(values: Retention) {
  const rawError = !Number.isInteger(values.raw_days) || values.raw_days < 1 || values.raw_days > 3650;
  const rollupError = !Number.isInteger(values.rollup_days) || values.rollup_days < 1 || values.rollup_days > 36500;
  const relationError = !rawError && !rollupError && values.rollup_days < values.raw_days;
  const advancedError = !Number.isInteger(values.batch_size) || values.batch_size < 1 || values.batch_size > 10000 || !Number.isInteger(values.interval_s) || values.interval_s < 60 || values.interval_s > 86400;
  return { rawError, rollupError, relationError, advancedError, invalid: rawError || rollupError || relationError || advancedError };
}

export default function RetentionPage() {
  const src = useAuthoringSource();
  const [edited, setEdited] = useState<Retention | null>(null);
  const [asking, setAsking] = useState(false);
  const [base, setBase] = useState<JsonObject | null>(null);
  const [saved, setSaved] = useState(false);
  const set = Boolean(src.config?.history_retention);
  const current = retentionValues(src.config);
  const values = edited ?? current;
  const { rawError, rollupError, relationError, advancedError, invalid } = retentionErrors(values);
  const dirty = !set || !deepEqual(values, current);
  const shorter = set ? SPANS.filter(([key]) => values[key] < current[key]) : [];
  const change = (key: keyof Retention, value: number) => { setEdited({ ...values, [key]: value }); setSaved(false); };
  const relation = relationError ? [{ code: 'relation', message: t('a2.edit.relation.ge', { left: `${t('alpha9.retention.rollupDays')} (${durationText(values.rollup_days * 86_400)})`, right: `${t('alpha9.retention.rawDays')} (${durationText(values.raw_days * 86_400)})` }) }] : [];
  const save = () => { setAsking(false); setBase(src.config ?? emptyRegistry()); };
  // Leaving the page with unsaved entries asks first; the save dialog has its own guard.
  const guard = useEditorGuard(edited !== null && !deepEqual(edited, current) && !base, () => setEdited(null));
  return <>
    <BackLink to="/settings">{t('alpha7.nav.settings')}</BackLink>
    <PageHead title={t('ux.retention.question')} sub={t('ux.retention.hint')} />
    {src.loading ? <Card><Spinner /></Card> : <Card>
      <Field label={t('ux.retention.raw')} errors={rawError ? [{ code: 'range', message: t('alpha9.retention.rawRange') }] : relation}>{props => <Input {...props} type="number" min={1} max={3650} step={1} value={values.raw_days || ''} onChange={event => change('raw_days', event.target.value === '' ? 0 : event.target.valueAsNumber)} />}</Field>
      <Field label={t('ux.retention.rollup')} errors={rollupError ? [{ code: 'range', message: t('alpha9.retention.rollupRange') }] : relation}>{props => <Input {...props} type="number" min={1} max={36500} step={1} value={values.rollup_days || ''} onChange={event => change('rollup_days', event.target.value === '' ? 0 : event.target.valueAsNumber)} />}</Field>
      {!set && <p className="ux-small">{t('ux.retention.unset')}</p>}
      {shorter.map(([key, name]) => <p key={key} className="text-warn">{t(`ux.retention.before.${name}`, { days: current[key] })}</p>)}
      <Collapsible title={t('ux.retention.expert')}><div className="grid gap-5 sm:grid-cols-2">
        <Field label={t('alpha9.retention.batch')}>{props => <Input {...props} type="number" min={1} max={10000} step={1} value={values.batch_size || ''} onChange={event => change('batch_size', event.target.value === '' ? 0 : event.target.valueAsNumber)} />}</Field>
        <SecondsField label={t('alpha9.retention.interval')} min={60} max={86400} value={values.interval_s} onChange={value => change('interval_s', value)} />
      </div>{advancedError && <p role="alert" className="mt-3 text-sm text-bad">{t('alpha9.retention.advancedError')}</p>}</Collapsible>
      <div><Button variant="primary" disabled={!dirty || invalid} disabledReason={t(dirty ? 'ux.retention.invalid' : 'ux.looks.unchanged')} onClick={() => { if (shorter.length) setAsking(true); else save(); }}>{t(shorter.length ? 'ux.retention.checkShorter' : 'ux.settings.check')}</Button></div>
      {saved && <p role="status" className="text-ok">{t('alpha9.retention.pending')}</p>}
    </Card>}
    <LogLimits />
    <p className="mt-4"><TextLink to="/settings/diagnostics/storage">{t('ux.storage.link')}</TextLink></p>
    {guard.confirmation}
    <Dialog open={asking} onOpenChange={setAsking} title={t('ux.retention.lose.title')} footer={<>
      <Button onClick={() => setAsking(false)}>{t('common.cancel')}</Button>
      <Button variant="primary" onClick={save}>{shorter.length === 1 ? t('ux.retention.lose.confirm', { days: values[shorter[0]![0]] }) : t('ux.retention.lose.both')}</Button>
    </>}>
      <Rows>{shorter.map(([key, name]) => <Row key={key} title={t(`ux.retention.lose.${name}`)} sub={t('ux.retention.lose.span', { before: current[key], after: values[key] })} />)}</Rows>
      {shorter.map(([key, name]) => <p key={key} className="mt-3 text-warn">{t(shorter.length === 1 ? 'ux.retention.lose.warn' : `ux.retention.lose.warn.${name}`, { days: current[key] - values[key] })}</p>)}
    </Dialog>
    {base && <DraftEditor base={base} input={values} dirty title={t('ux.retention.check')} onClose={() => setBase(null)} onSaved={() => { setEdited(null); setSaved(true); }} plan={() => ({ config: { ...base, history_retention: { ...asObject(base.history_retention), ...values } } })}>
      <Rows>{SPANS.map(([key, name]) => <Row key={key} title={t(`ux.retention.lose.${name}`)} sub={t('ux.retention.days', { days: values[key] })} />)}</Rows>
      <p className="mt-3 text-sm text-muted">{t('alpha9.retention.deleteEffect')}</p>
    </DraftEditor>}
  </>;
}
