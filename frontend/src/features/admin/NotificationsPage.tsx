import { useState } from 'react';
import { BackLink, Card, Grid, PageHead, Row, Rows, Section, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/controls';
import { Field, Input, Select } from '@/components/ui/form';
import { Spinner } from '@/components/ui/layout';
import { DraftEditor } from '@/features/authoring/DraftEditor';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { asObject, emptyRegistry } from '@/features/authoring/model';
import { t } from '@/i18n';
import { spanWords } from '@/lib/duration';
import { deepEqual, type JsonObject } from '@/lib/json';

export function noticeSettings(config: JsonObject | null) {
  const notices = asObject(config?.notifications);
  return { ...notices, signal: { enabled: true, debounce_s: 30, clear_after_s: 10, min_update_s: 300, ...asObject(notices.signal) },
    configuration: { enabled: false, debounce_s: 60, clear_after_s: 10, min_update_s: 300, ...asObject(notices.configuration) }, max_items: notices.max_items ?? 10 };
}
type Settings = ReturnType<typeof noticeSettings>;
type Axis = 'signal' | 'configuration';

/** The server keeps seconds. The first wait and taking a notice away are a matter of seconds, repeating one of minutes. */
const TIMES = [['debounce_s', 'wait', 1], ['min_update_s', 'again', 60], ['clear_after_s', 'clear', 1]] as const;
const valid = (settings: Settings) => (['signal', 'configuration'] as const).every(axis => TIMES.every(([key]) => { const value = Number(settings[axis][key]); return Number.isInteger(value) && value >= 0 && value <= 86400; }))
  && Number.isInteger(settings.max_items) && Number(settings.max_items) >= 1 && Number(settings.max_items) <= 10;

/** What happens from eight o'clock on with these choices. */
function Example({ settings, axis }: { settings: Settings; axis: Axis }) {
  const policy = settings[axis];
  // An emptied field is not a number yet: show no time instead of failing.
  // A clock time on the full minute; anything shorter is said as a span after eight o'clock.
  const moment = (after: number) => !Number.isFinite(after) ? '–' : after % 60 ? t('ux.notices.later', { span: spanWords(after) })
    : t('ux.notices.at', { time: new Intl.DateTimeFormat('de-DE', { hour: '2-digit', minute: '2-digit', timeZone: 'UTC' }).format(Date.UTC(2000, 0, 1, 8) + after * 1000) });
  const first = Number(policy.debounce_s);
  return <Section title={t('ux.notices.example')}>
    <Rows>
      <Row title={moment(0)} sub={t(`ux.notices.example.${axis}`)} />
      {policy.enabled ? <>
        <Row title={moment(first)} sub={t('ux.notices.example.first')} />
        <Row title={moment(first + Number(policy.min_update_s))} sub={t('ux.notices.example.later')} />
      </> : <Row title={t('ux.notices.example.off')} />}
    </Rows>
    <p className="ux-small">{t('ux.notices.example.note')}</p>
  </Section>;
}

export default function NotificationsPage() {
  const source = useAuthoringSource();
  const [axis, setAxis] = useState<Axis>('signal');
  const [edited, setEdited] = useState<Settings | null>(null);
  const [base, setBase] = useState<JsonObject | null>(null);
  const [saved, setSaved] = useState(false);
  const current = noticeSettings(source.config);
  const settings = edited ?? current;
  const change = (next: Settings) => { setEdited(next); setSaved(false); };
  const policy = settings[axis];
  const set = (key: string, value: unknown) => change({ ...settings, [axis]: { ...policy, [key]: value } });
  const dirty = !deepEqual(settings, current);
  // Leaving the page with unsaved entries asks first; the save dialog has its own guard.
  const guard = useEditorGuard(dirty && !base, () => setEdited(null));
  return <>
    <BackLink to="/settings">{t('alpha7.nav.settings')}</BackLink>
    <PageHead title={t('ux.settings.notices.sub')} sub={t('ux.notices.hint')} />
    {source.loading ? <Card><Spinner /></Card> : <Grid>
      <Stack>
        <Card>
          <Field label={t('ux.notices.reason')}>{props => <Select {...props} value={axis} onChange={event => setAxis(event.target.value as Axis)}>
            <option value="signal">{t('ux.notices.reason.signal')}</option>
            <option value="configuration">{t('ux.notices.reason.configuration')}</option>
          </Select>}</Field>
          <Checkbox checked={Boolean(policy.enabled)} onCheckedChange={enabled => set('enabled', enabled)} label={t('ux.notices.tell')} />
          {TIMES.map(([key, label, unit]) => <Field key={`${axis}-${key}`} label={t(`ux.notices.${label}`)}>{props => <Input {...props} type="number" min={0} max={86400 / unit} step="any" value={Number.isNaN(Number(policy[key])) ? '' : Math.round(Number(policy[key]) / unit * 100) / 100} onChange={event => set(key, event.target.value === '' ? Number.NaN : Math.round(event.target.valueAsNumber * unit))} />}</Field>)}
          <Field label={t('ux.notices.items')}>{props => <Input {...props} type="number" min={1} max={10} step={1} value={Number(settings.max_items) || ''} onChange={event => change({ ...settings, max_items: event.target.value === '' ? 0 : event.target.valueAsNumber })} />}</Field>
          {!valid(settings) && <p role="alert" className="text-bad">{t('ux.notices.invalid')}</p>}
          <div><Button variant="primary" disabled={!dirty || !valid(settings)} disabledReason={t(dirty ? 'ux.notices.invalid' : 'ux.looks.unchanged')} onClick={() => setBase(source.config ?? emptyRegistry())}>{t('ux.settings.check')}</Button></div>
          {saved && <p role="status" className="text-ok">{t('ux.settings.saved')}</p>}
        </Card>
      </Stack>
      <Stack><Example settings={settings} axis={axis} /></Stack>
    </Grid>}
    {guard.confirmation}
    {base && <DraftEditor base={base} input={settings} dirty={!deepEqual(settings, noticeSettings(base))} title={t('ux.notices.check')} onClose={() => setBase(null)} onSaved={() => { setEdited(null); setSaved(true); }} plan={() => ({ config: { ...base, config_schema_version: Math.max(2, Number(base.config_schema_version ?? 1)), notifications: settings } })}>
      <Rows>
        {(['signal', 'configuration'] as const).map(item => <Row key={item} title={t(`ux.notices.reason.${item}`)} sub={settings[item].enabled ? t('ux.notices.summary', { wait: spanWords(Number(settings[item].debounce_s)), again: spanWords(Number(settings[item].min_update_s)), clear: spanWords(Number(settings[item].clear_after_s)) }) : t('ux.notices.example.off')} />)}
      </Rows>
    </DraftEditor>}
  </>;
}
