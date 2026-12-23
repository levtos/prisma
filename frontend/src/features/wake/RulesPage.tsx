import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Actions, Card, Grid, PageHead, Row, Rows, TextButton, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, Input } from '@/components/ui/form';
import type { ChangeLine } from '@/components/changeLines';
import { useEditorBase } from '@/features/authoring/DraftEditor';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { asObject, str } from '@/features/authoring/model';
import { useSave } from '@/features/authoring/useSave';
import { detailHref, type Detail } from '@/features/contracts/detail/useDetail';
import { WakePlanningDialog } from '@/features/contracts/WakePlanningDialog';
import { t } from '@/i18n';
import { durationText } from '@/lib/duration';
import { flowOf } from '@/features/contracts/detail/sleep';
import { profileOf, ruleLines, withSettings, type Wake } from './model';

export function RulesPage({ detail, wake }: { detail: Detail; wake: Wake }) {
  const [all, setAll] = useState(false); const base = useEditorBase();
  return <>
    <PageHead title={t('ux.wake.edit')} sub={t('ux.wake.rules.sub')} />
    <Grid>
      <Card>
        <h2 className="ux-h2">{t('ux.wake.rules')}</h2>
        <Rows>{ruleLines(wake).map(line => <Row key={line.title} title={line.title} sub={line.sub} />)}</Rows>
        <p className="ux-small">{t('ux.wake.rules.first')}</p>
        <Actions><TextLink to={detailHref(detail.id, 'day')}>{t('ux.wake.rules.day')}</TextLink><TextLink to={detailHref(detail.id, 'order')}>{t('ux.wake.rules.order')}</TextLink>{wake.entry?.parameterSchema && <TextButton onClick={() => setAll(true)}>{t('ux.wake.rules.all')}</TextButton>}</Actions>
      </Card>
      <TimesForm key={JSON.stringify(wake.settings)} detail={detail} wake={wake} />
    </Grid>
    {all && wake.entry?.parameterSchema && <WakePlanningDialog envelope={detail.live?.[flowOf(detail) ?? '']} base={base} contractId={wake.id} parameterSchema={wake.entry.parameterSchema} onClose={() => setAll(false)} />}
  </>;
}

const hoursOf = (minutes: unknown) => typeof minutes === 'number' ? String(Math.round(minutes / 60 * 100) / 100) : '';
function TimesForm({ detail, wake }: { detail: Detail; wake: Wake }) {
  const base = useEditorBase(); const navigate = useNavigate(); const { settings } = wake;
  const weekday = profileOf(settings, 'weekday'); const weekend = profileOf(settings, 'weekend');
  // The first published version of the plan knows no start of the time before sleeping.
  const evening = Number(wake.contract.type_version) > 1; const phases = wake.inputs.includes('wake_limits');
  const saved = { work: str(weekday.wake_time), free: str(weekend.wake_time), hours: hoursOf(weekend.minimum_sleep_minutes), beforeWork: str(settings.before_workday) || '23:00', beforeFree: str(settings.before_free_day) || '00:00' };
  const [form, setForm] = useState(saved); const [tried, setTried] = useState(false);
  const dirty = JSON.stringify(form) !== JSON.stringify(saved); const back = detailHref(detail.id, undefined, '?tab=config');
  const guard = useEditorGuard(dirty, () => void navigate(back), false, () => undefined); const { review, dialog } = useSave(() => guard.finish());
  const minutes = form.hours.trim() === '' ? null : Math.round(Number(form.hours) * 60); const badHours = minutes !== null && !(minutes > 0 && minutes <= 1440);
  const names = { work: t('ux.wake.form.work'), free: t('ux.wake.form.free'), beforeWork: t('ux.wake.form.beforeWork'), beforeFree: t('ux.wake.form.beforeFree') };
  const times = evening ? ['work', 'free', 'beforeWork', 'beforeFree'] as const : ['work', 'free'] as const;
  const time = (key: keyof typeof names) => <Field label={names[key]} errors={tried && !form[key] ? [{ code: 'missing', message: t('ux.wake.form.missing') }] : []}>{props => <Input {...props} type="time" value={form[key]} onChange={event => setForm({ ...form, [key]: event.target.value })} />}</Field>;
  const check = () => {
    setTried(true); if (badHours || times.some(key => !form[key])) return;
    const span = (value: unknown) => typeof value === 'number' ? durationText(value * 60) : t('ux.diff.nothing');
    const lines: ChangeLine[] = [
      ...times.filter(key => form[key] !== saved[key]).map(key => ({ label: names[key], text: t('ux.diff.fromTo', { before: t('ux.time.clock', { time: saved[key] }), after: t('ux.time.clock', { time: form[key] }) }) })),
      ...form.hours !== saved.hours ? [{ label: t('ux.wake.form.sleep.name'), text: t('ux.diff.fromTo', { before: span(weekend.minimum_sleep_minutes), after: span(minutes) }) }] : [],
    ];
    if (!lines.length) { review({ base, config: base }); return; }
    const profiles = { ...asObject(settings.profiles), weekday: { ...weekday, wake_time: form.work }, weekend: { ...weekend, wake_time: form.free, ...(form.hours !== saved.hours ? { minimum_sleep_minutes: minutes } : {}) } };
    review({ base, lines, config: withSettings(base, wake, { profiles, ...(form.beforeWork !== saved.beforeWork ? { before_workday: form.beforeWork } : {}), ...(form.beforeFree !== saved.beforeFree ? { before_free_day: form.beforeFree } : {}) }) });
  };
  return <Card>
    {time('work')}{time('free')}
    <Field label={t('ux.wake.form.sleep')} hint={t('ux.wake.form.sleep.hint')} errors={badHours ? [{ code: 'range', message: t('ux.wake.form.sleep.bad') }] : []}>{props => <Input {...props} type="number" inputMode="decimal" min={0.25} max={24} step={0.25} value={form.hours} onChange={event => setForm({ ...form, hours: event.target.value })} />}</Field>
    {evening && <>{time('beforeWork')}{time('beforeFree')}</>}
    <p className="ux-small">{[phases ? t('ux.wake.form.floor') : settings.wake_floor ? t('ux.wake.form.floorAt', { time: str(settings.wake_floor) }) : '', evening ? t('ux.wake.form.evening') : ''].filter(Boolean).join(' ')}</p>
    <Actions><Button onClick={() => guard.requestClose()}>{t('ux.set.cancel')}</Button><Button variant="primary" onClick={check}>{t('ux.set.check')}</Button></Actions>
    {dialog}{guard.confirmation}
  </Card>;
}
