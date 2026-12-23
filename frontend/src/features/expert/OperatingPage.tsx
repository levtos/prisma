import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Card, Grid, PageHead, Row, Rows, TextButton, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Field, Input, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import type { OperationSettings } from '@/features/admin/operations';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { useSystem } from '@/features/settings/system';
import { t } from '@/i18n';
import { api, ApiError, describeError } from '@/lib/api';

/** The one waiting time everybody meets; the other values are chosen from the list. */
const WAIT = 'load_interactive_wait_s';

/** Operating values in short: what applies now, what is stored, and one value to change. */
export default function OperatingPage() {
  const client = useQueryClient();
  const system = useSystem();
  const query = useQuery({ queryKey: ['operations-settings'], queryFn: ({ signal }) => api<OperationSettings>('operations/settings', { signal }), refetchOnWindowFocus: false, refetchOnReconnect: false });
  const [chosen, setChosen] = useState(WAIT);
  const [values, setValues] = useState<Record<string, number>>({});
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [saved, setSaved] = useState(false);
  const fields = query.data?.settings ?? [];
  const field = fields.find(item => item.key === chosen) ?? fields[0];
  const wait = fields.find(item => item.key === WAIT);
  const next = (key: string, stored: number) => values[key] ?? stored;
  const changed = fields.filter(item => next(item.key, item.value) !== item.value);
  const invalid = fields.filter(item => { const value = next(item.key, item.value); return !Number.isFinite(value) || value < item.minimum || value > item.maximum || item.integer && !Number.isInteger(value); });
  const guard = useEditorGuard(changed.length > 0, () => setValues({}), busy);
  const change = (patch: Record<string, number>) => { setValues(current => ({ ...current, ...patch })); setSaved(false); setError(''); };
  const save = async () => {
    setBusy(true); setError('');
    try {
      const result = await api<OperationSettings>('operations/settings', { method: 'PUT', body: Object.fromEntries(fields.map(item => [item.key, next(item.key, item.value)])) });
      client.setQueryData(['operations-settings'], result); setValues({}); setSaved(true); setConfirm(false);
    } catch (failure) { setError(failure instanceof ApiError && failure.issues.length ? failure.issues.map(issue => issue.message).join(' ') : describeError(failure)); setConfirm(false); }
    finally { setBusy(false); }
  };
  const load = system.service?.load?.state;
  return <>
    <PageHead title={t('b26.operations.title')} sub={t('ux.run.sub')} />
    {query.isPending && <Spinner />}
    {query.isError && <Notice tone="bad">{describeError(query.error)}</Notice>}
    {query.data?.notice && <Notice tone="warn">{t(query.data.notice === 'operations_missing' ? 'b26.operations.missing' : 'b26.operations.invalid')}</Notice>}
    {field && <Grid>
      <Rows className="self-start">
        {wait && <Row title={t('ux.run.wait')} sub={t('ux.run.waitValues', { active: wait.active_value, stored: wait.value, unit: wait.unit })} />}
        <Row title={t('ux.run.load')} sub={load ? t(`ux.run.load.${load}`) : t('ux.run.noMeasure')} to="/settings/system" />
        <Row title={t('ux.run.output')} sub={t(system.paused ? 'ux.run.paused' : system.published ? 'ux.run.sending' : 'ux.run.unconfirmed')} to="/settings/system/output" />
      </Rows>
      <Card>
        <Field label={t('ux.run.setting')}>{props => <Select {...props} value={field.key} onChange={event => setChosen(event.target.value)}>
          {fields.map(item => <option key={item.key} value={item.key}>{item.name}</option>)}
        </Select>}</Field>
        <Field label={t('ux.run.value', { unit: field.unit })} className="mt-3" hint={field.explanation}
          errors={invalid.includes(field) ? [{ code: 'range', message: t(field.integer ? 'b26.operations.integerRange' : 'b26.operations.validRange', { min: field.minimum, max: field.maximum, unit: field.unit }) }] : []}>
          {props => <Input {...props} type="number" min={field.minimum} max={field.maximum} step={field.integer ? 1 : 'any'} disabled={busy}
            value={Number.isFinite(next(field.key, field.value)) ? next(field.key, field.value) : ''} onChange={event => change({ [field.key]: event.target.valueAsNumber })} />}
        </Field>
        <div className="ux-actions mt-3 gap-x-5">
          <TextButton disabled={busy} onClick={() => change({ [field.key]: field.default })}>{t('ux.run.oneDefault')}</TextButton>
          <TextButton disabled={busy} onClick={() => change(Object.fromEntries(fields.map(item => [item.key, item.default])))}>{t('ux.run.allDefaults')}</TextButton>
        </div>
        <div className="ux-actions mt-4">
          <Button variant="primary" disabled={busy || !changed.length || invalid.length > 0} disabledReason={t(invalid.length ? 'a2.edit.operationsInvalid' : 'ux.run.unchanged')} onClick={() => setConfirm(true)}>{t('a2.edit.check')}</Button>
        </div>
        {saved && <Notice className="mt-3" tone="ok">{t('b26.operations.saved')}</Notice>}
        {error && <Notice className="mt-3" tone="bad">{error}</Notice>}
      </Card>
    </Grid>}
    <p className="mt-4"><TextLink to="/settings/operations/all">{t('ux.sources.allSettings')}</TextLink></p>
    <Dialog open={confirm} onOpenChange={open => !busy && setConfirm(open)} title={t(changed.every(item => item.restart_required) ? 'ux.run.nextStart' : 'ux.run.confirmTitle')} footer={<>
      <Button disabled={busy} onClick={() => setConfirm(false)}>{t('common.cancel')}</Button>
      <Button variant="primary" disabled={busy} onClick={() => void save()}>{t('ux.run.save')}</Button>
    </>}>
      <Rows>{changed.map(item => <Row key={item.key} title={item.name} sub={t('ux.run.change', { from: item.value, to: next(item.key, item.value), unit: item.unit })} />)}</Rows>
      <p className="mt-3">{t(changed.every(item => item.restart_required) ? 'ux.run.afterRestart' : changed.some(item => item.restart_required) ? 'ux.run.partlyRestart' : 'ux.run.atOnce')}</p>
    </Dialog>
    {guard.confirmation}
  </>;
}
