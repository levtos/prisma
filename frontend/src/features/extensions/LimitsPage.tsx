import { ShieldCheck, Wrench } from 'lucide-react';
import { BackLink, ButtonLink, Card, Grid, PageHead, Row, Rows, Section, Stack } from '@/components/ui/blocks';
import { t } from '@/i18n';

/** Honest words about what files can do and what still needs a new version of the app. */
export default function LimitsPage() {
  const rows = (group: 'files' | 'build' | 'bounds', parts: string[], icon: typeof Wrench) =>
    <Rows>{parts.map(part => <Row key={part} icon={icon} title={t(`ux.tools.limits.${group}.${part}`)} sub={t(`ux.tools.limits.${group}.${part}.sub`)} />)}</Rows>;
  return <>
    <BackLink to="/tools">{t('ux.tools.title')}</BackLink>
    <PageHead title={t('ux.tools.limits.title')} sub={t('ux.tools.limits.sub')} />
    <Grid>
      <Stack>
        <Section title={t('ux.tools.limits.files')}>{rows('files', ['rules', 'tools', 'python', 'read'], Wrench)}</Section>
        <Card><p>{t('ux.tools.limits.start')}</p><ButtonLink primary to="/tools/new">{t('ux.tools.new.title')}</ButtonLink></Card>
      </Stack>
      <Stack>
        <Section title={t('ux.tools.limits.build')}>{rows('build', ['ways', 'pages', 'libraries', 'security'], Wrench)}</Section>
        <Section title={t('ux.tools.limits.bounds')}>{rows('bounds', ['closed', 'time', 'memory', 'first'], ShieldCheck)}</Section>
      </Stack>
    </Grid>
  </>;
}
