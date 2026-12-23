import { BackLink, PageHead, Row, Rows } from '@/components/ui/blocks';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { clockOf } from '@/lib/when';
import { moment, readState, useCalendars } from './calendar';
import { HOME } from './MailboxHome';

/** "Reicht der Kalender?": read, still valid after a failure, too old, or never read. */
export default function StatusPage() {
  const { active, calendars, status } = useCalendars();
  return <>
    <BackLink to={HOME}>{t('ux.mailbox.back')}</BackLink>
    <PageHead title={t('ux.mailbox.status')} sub={t('ux.mailbox.status.page')} />
    {active.isPending || status.isPending ? <Spinner /> : status.isError ? <Notice tone="bad">{describeError(status.error)}</Notice> : <Rows>
      {calendars.map(calendar => {
        const state = readState(calendar.status);
        const until = calendar.status?.expires_at ?? '';
        const [title, sub] = state === 'ok' ? [t('ux.mailbox.status.ok'), t('ux.mailbox.status.ok.sub', { until: moment(until) })]
          : state === 'failing' ? [t('ux.mailbox.status.failing', { time: clockOf(until) }), t('ux.mailbox.status.failing.sub')]
            : state === 'old' ? [t('ux.mailbox.unknown'), t('ux.mailbox.status.old.sub')]
              : [t('ux.mailbox.status.never'), t('ux.mailbox.read.never')];
        return <Row key={calendar.id} title={t('ux.mailbox.status.row', { calendar: calendar.name, state: title })} sub={sub} to={state === 'old' || state === 'never' ? `${HOME}/source?id=${encodeURIComponent(calendar.id)}` : undefined} />;
      })}
      <Row title={t('ux.calendar.add')} to="/sources/devices?add=calendar" />
    </Rows>}
  </>;
}
