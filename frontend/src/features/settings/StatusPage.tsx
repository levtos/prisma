import { useLocation } from 'react-router';
import { BackLink, ButtonLink, Card, Grid, Hero, PageHead, Row, Rows, Stack, TextLink } from '@/components/ui/blocks';
import { useNeeds } from '@/features/attention/useNeeds';
import { t } from '@/i18n';
import { programVersion } from '@/lib/programVersion';
import { clockOf, whenText } from '@/lib/when';
import { useNow } from '@/lib/now';
import { headline, problems, useLastSent, useSystem, type System } from './system';

function Status() {
  const system = useSystem(); const { needs } = useNeeds();
  const sub = [system.checkedAt && t('ux.status.checkedAt', { time: clockOf(system.checkedAt) }), system.info && t('ux.status.version', { version: programVersion(system.info.version) })].filter(Boolean).join(' · ');
  const found = problems(system); const first = needs[0];
  return <>
    <BackLink to="/settings">{t('alpha7.nav.settings')}</BackLink>
    <PageHead title={t('ux.status.question')} sub={sub || undefined} />
    <Grid>
      <Stack>
        <Card>
          <Hero sub={t(system.paused ? 'ux.status.paused' : system.published ? 'ux.status.sent' : 'ux.status.unconfirmed')}>{headline(system)}</Hero>
          {system.ha !== undefined && <p className={system.ha ? 'text-ok' : 'text-warn'}>{t(system.ha ? 'ux.status.connected' : 'ux.status.disconnected')}</p>}
          <div className="ux-actions"><ButtonLink to="/settings/system/output">{t('ux.status.output')}</ButtonLink></div>
        </Card>
      </Stack>
      <Stack>
        <Rows>
          {found.map(problem => <Row key={problem.key} title={problem.title} to={problem.to} />)}
          {first && <Row title={first.title} sub={first.action.label} to={first.action.to} />}
          <Row title={t('ux.status.checkSetup')} to="/settings/installation" />
          <Row title={t('ux.status.tasks')} to="/attention" />
        </Rows>
        <TextLink to="/settings/system/all">{t('ux.settings.details')}</TextLink>
      </Stack>
    </Grid>
  </>;
}

/** What goes out to Home Assistant: running, paused or not yet confirmed. */
function Output({ system, sent }: { system: System; sent: number | undefined }) {
  const now = useNow();
  const kind = system.paused ? 'paused' : system.published ? 'running' : 'open';
  return <>
    <BackLink to="/settings/system">{t('ux.status.question')}</BackLink>
    <PageHead title={t(`ux.output.${kind}`)} sub={t(`ux.output.${kind}.sub`)} />
    <Stack>
      <Card>
        <Hero sub={t(system.ha === false ? 'ux.output.checking' : 'ux.output.linked')}>{sent ? t('ux.output.last', { when: whenText(sent, now) }) : t('ux.output.never')}</Hero>
        <div className="ux-actions"><ButtonLink primary to="/settings/connections">{t('ux.output.connection')}</ButtonLink></div>
      </Card>
      <TextLink to="/settings/diagnostics/system-state">{t('ux.output.control')}</TextLink>
    </Stack>
  </>;
}

function OutputPage() {
  const system = useSystem(); const sent = useLastSent();
  return <Output system={system} sent={sent} />;
}

export default function StatusRoute() {
  return useLocation().pathname.endsWith('/output') ? <OutputPage /> : <Status />;
}
