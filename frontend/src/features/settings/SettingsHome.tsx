import { Bell, History, KeyRound, Link2, ListChecks, Palette, Settings, Users, Wrench } from 'lucide-react';
import { ButtonLink, Card, Grid, Hero, PageHead, Row, Rows, Section, Stack } from '@/components/ui/blocks';
import { useNeeds } from '@/features/attention/useNeeds';
import { t } from '@/i18n';
import { clockOf } from '@/lib/when';
import { headline, problems, useSystem } from './system';

/** The start of the settings: how Prisma is doing first, then what can be changed. */
export default function SettingsHome() {
  const system = useSystem(); const { needs } = useNeeds();
  const line = system.state === 'checking' ? t('ux.settings.checking') : needs[0]?.title ?? problems(system)[0]?.title ?? t('ux.settings.fine');
  return <>
    <PageHead title={t('ux.settings.question')} sub={t('ux.settings.hint')} />
    <Grid>
      <Stack>
        <Card>
          <Hero sub={line}>{headline(system)}</Hero>
          <div className="ux-actions"><ButtonLink primary to="/settings/system">{t('ux.status.question')}</ButtonLink></div>
        </Card>
        <Section title={t('ux.settings.setUp')}>
          <Rows>
            <Row icon={ListChecks} title={t('ux.settings.setup')} sub={t('ux.settings.setup.sub')} to="/settings/installation" />
            <Row icon={Link2} title={t('ux.settings.connections')} sub={system.checkedAt ? t('ux.settings.checkedAt', { time: clockOf(system.checkedAt) }) : undefined} to="/settings/connections" />
            <Row icon={Users} title={t('ux.looks.title')} sub={t('ux.looks.hint')} to="/settings/people" />
            <Row icon={Palette} title={t('ux.look.title')} sub={t('ux.settings.appearance.sub')} to="/settings/appearance" />
          </Rows>
        </Section>
      </Stack>
      <Stack>
        <Section title={t('ux.settings.yours')}>
          <Rows>
            <Row icon={Bell} title={t('ux.settings.notices')} sub={t('ux.settings.notices.sub')} to="/settings/notifications" />
            <Row icon={History} title={t('ux.settings.retention')} sub={t('ux.settings.retention.sub')} to="/settings/retention" />
          </Rows>
        </Section>
        <Section title={t('ux.settings.more')}>
          <Rows>
            <Row icon={Wrench} title={t('ux.settings.tools')} sub={t('ux.settings.tools.sub')} to="/settings/extensions" />
            <Row icon={KeyRound} title={t('ux.settings.access')} sub={t('ux.settings.access.sub')} to="/settings/keys" />
            <Row icon={Settings} title={t('expert.title')} sub={t('ux.settings.expert.sub')} to="/settings/expert" />
          </Rows>
        </Section>
      </Stack>
    </Grid>
  </>;
}
