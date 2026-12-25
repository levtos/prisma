import { readableName } from '@/features/ask/shipped';
import { CalendarDays, CalendarX, Check, House, Radio } from 'lucide-react';
import { BackLink, PageHead, Row, Rows, Stack, TextLink } from '@/components/ui/blocks';
import { Notice } from '@/components/ui/layout';
import { asArray, asObject, str } from '@/features/authoring/model';
import { sourceHref } from '@/features/authoring/ObjectReadLinks';
import { useCalendarStatus } from '@/features/sources/CalendarSourceStatus';
import { t } from '@/i18n';
import { isObject } from '@/lib/json';
import { useNow } from '@/lib/now';
import { useActiveExport } from '@/lib/queries';
import { clockOf, sinceText, spanOf, whenText } from '@/lib/when';
import { lastSentText, useLastInput, useLastSent, useSystem } from './system';

/** When did the last answer arrive? Receiving and sending are told apart. */
export default function ConnectionsPage() {
  const system = useSystem(); const now = useNow(); const config = useActiveExport().data;
  const sent = useLastSent(); const last = useLastInput(); const input = typeof last === 'object' ? last : null;
  const hasCalendar = asArray(config?.bindings).filter(isObject).some(item => asObject(item.adapter).kind === 'ha_calendar');
  const calendars = useCalendarStatus(hasCalendar).data ?? [];
  const source = input && asArray(config?.sources).filter(isObject).find(item => item.source_id === input.sourceId);
  const failed = calendars.filter(row => row.error_code || row.coverage?.gap);
  const read = calendars.map(row => Date.parse(row.fetched_at ?? '')).filter(Number.isFinite).sort((a, b) => b - a)[0];
  const ha = system.ha === undefined ? t('ux.settings.checking')
    : !system.ha ? system.haGoneSince ? t('ux.connections.goneSince', { since: sinceText(system.haGoneSince, now) }) : t('ux.connections.gone')
      : system.checkedAt ? t('ux.connections.connected', { time: clockOf(system.checkedAt) }) : t('ux.status.connected');
  return <>
    <BackLink to="/settings">{t('alpha7.nav.settings')}</BackLink>
    <PageHead title={t('ux.settings.connections')} sub={t('ux.connections.hint')} />
    <Stack>
      {system.service?.mqtt_mode === 'disabled' && system.service.mqtt_external_settings_present === true && <Notice tone="warn">{t('alpha10.mqtt.disabledHint')}</Notice>}
      <Rows>
        <Row icon={House} title={t('ux.connections.ha')} sub={ha} to="/settings/connections/all" />
        <Row icon={Radio} title={t('ux.connections.input')} sub={input ? t(now - input.at < 60_000 ? 'ux.connections.now' : 'ux.connections.ago', { name: readableName(str(source?.display_name)) || t('ux.need.aSource'), span: spanOf(now - input.at) }) : t(`ux.connections.input.${String(last)}`)} to={source ? sourceHref(input!.sourceId) : '/sources/devices'} />
        <Row icon={Check} title={t('ux.connections.output')} sub={system.paused ? t('ux.status.paused') : lastSentText(sent, 'ux.connections.sent', now)} to="/settings/system/output" />
        {hasCalendar && <Row icon={failed.length ? CalendarX : CalendarDays} title={t('ux.connections.calendar')} sub={failed.length ? t('ux.connections.calendarStale') : read ? t('ux.connections.calendarRead', { when: whenText(read, now) }) : t('ux.connections.calendarOpen')} to="/mailbox/calendar/status" />}
      </Rows>
      <TextLink to="/settings/connections/all">{t('ux.settings.details')}</TextLink>
    </Stack>
  </>;
}
