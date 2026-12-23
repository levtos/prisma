import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { Actions, BackLink, ButtonLink, Card, Grid, Hero, PageHead, Row, Rows, Stack, TextButton, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Field, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { useOpenSetup } from '@/lib/setup-context';
import { SetupError, setupRequest, type SetupStatus } from '@/setup/setup';
import { useSystem } from './system';

const useSetupStatus = () => useQuery({ queryKey: ['setup', 'status'], queryFn: () => setupRequest<SetupStatus>('status'), retry: false });
const useBridge = () => useQuery({ queryKey: ['setup', 'bridge'], queryFn: () => setupRequest<{ state: string }>('bridge'), retry: false });

/** Step 1: is Prisma connected, is there a store, does the link to Home Assistant stand? */
function Steps() {
  const system = useSystem(); const status = useSetupStatus(); const bridge = useBridge(); const openSetup = useOpenSetup();
  const linked = bridge.data?.state === 'active';
  const stored = status.data?.database_configured;
  return <>
    <BackLink to="/settings">{t('alpha7.nav.settings')}</BackLink>
    <PageHead title={t('ux.setup.title')} sub={t('ux.setup.step', { n: 1, what: t('ux.setup.step.connection') })} />
    <Grid>
      <Stack>
        <Card>
          <Hero sub={t('ux.setup.kept')}>{system.ha === undefined ? t('ux.settings.checking') : t(system.ha ? 'ux.setup.connected' : 'ux.setup.notConnected')}</Hero>
          <div className="ux-actions"><ButtonLink primary to="/settings/installation/storage">{t('ux.setup.toStorage')}</ButtonLink></div>
        </Card>
      </Stack>
      <Stack>
        <Rows>
          <Row title={t('ux.setup.row.connection')} sub={t(system.ha ? 'ux.setup.checked' : 'ux.setup.open')} to="/settings/connections" />
          <Row title={t('ux.setup.row.storage')} sub={t(stored ? 'ux.setup.present' : 'ux.setup.open')} to="/settings/installation/storage" />
          <Row title={t('ux.setup.row.link')} sub={t(linked ? 'ux.setup.check' : 'ux.setup.open')} to="/settings/installation/link" />
        </Rows>
        <TextButton onClick={openSetup}>{t('ux.setup.assistant')}</TextButton>
        <TextLink to="/settings/installation/all">{t('ux.settings.details')}</TextLink>
      </Stack>
    </Grid>
  </>;
}

/** Step 2: the existing store comes first; a new one runs through the assistant with its confirmations. */
function Storage() {
  const status = useSetupStatus(); const openSetup = useOpenSetup(); const navigate = useNavigate();
  const stored = status.data?.database_configured === true;
  const [chosen, setChosen] = useState<'keep' | 'new'>('keep');
  const choice = stored ? chosen : 'new';
  return <>
    <BackLink to="/settings/installation">{t('ux.setup.title')}</BackLink>
    <PageHead title={t('ux.setup.storage.title')} sub={t('ux.setup.step', { n: 2, what: t('ux.setup.step.storage') })} />
    <Card>
      {status.isPending ? <Spinner /> : <Field label={t('ux.setup.storage')}>{props => <Select {...props} value={choice} onChange={event => setChosen(event.target.value as 'keep' | 'new')}>
        {stored && <option value="keep">{t('ux.setup.storage.keep')}</option>}
        <option value="new">{t('ux.setup.storage.new')}</option>
      </Select>}</Field>}
      {status.isError && <Notice tone="warn">{t('ux.setup.unreadable')}</Notice>}
      <Actions>
        <ButtonLink to="/settings/installation">{t('ux.setup.back')}</ButtonLink>
        <Button variant="primary" disabled={status.isPending} disabledReason={t('ux.settings.checking')} onClick={() => { if (choice === 'keep') void navigate('/settings/installation/link'); else openSetup(); }}>{t('ux.setup.checkChoice')}</Button>
      </Actions>
    </Card>
  </>;
}

/** Step 3: the existing link stays unless someone replaces it on purpose. */
function Link() {
  const status = useSetupStatus(); const bridge = useBridge(); const openSetup = useOpenSetup(); const navigate = useNavigate();
  const cache = useQueryClient();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<{ tone: 'ok' | 'warn' | 'bad'; text: string } | null>(null);
  const linked = bridge.data?.state === 'active';
  const replace = async () => {
    setBusy(true);
    try {
      const result = await setupRequest<{ created: boolean }>('bridge_configure', { confirm: true }, status.data?.csrf_token);
      setOutcome(result.created ? { tone: 'ok', text: t('ux.setup.replaced') } : { tone: 'warn', text: t('ux.setup.oldStays') });
      await cache.invalidateQueries({ queryKey: ['setup', 'bridge'] });
    } catch (error) {
      setOutcome({ tone: 'bad', text: error instanceof SetupError ? error.message : t('ux.setup.unreadable') });
    } finally { setBusy(false); setAsking(false); }
  };
  return <>
    <BackLink to="/settings/installation/storage">{t('ux.setup.storage.title')}</BackLink>
    <PageHead title={t('ux.setup.ready.title')} sub={t('ux.setup.step', { n: 3, what: t('ux.setup.step.result') })} />
    <Stack>
      {outcome && <Notice tone={outcome.tone}>{outcome.text}</Notice>}
      <Card>
        {bridge.isPending ? <Spinner /> : <Hero sub={t(linked ? 'ux.setup.linkStays' : 'ux.setup.linkMissing.sub')}>{t(linked ? 'ux.setup.linkChecked' : 'ux.setup.linkMissing')}</Hero>}
        <Actions>
          <Button disabled={bridge.isPending || !status.data?.csrf_token} disabledReason={t('ux.setup.unreadable')} onClick={() => setAsking(true)}>{t('ux.setup.replace')}</Button>
          <Button variant="primary" onClick={() => { if (status.data && !status.data.onboarding_complete) openSetup(); else void navigate('/settings'); }}>{t('ux.setup.finish')}</Button>
        </Actions>
      </Card>
    </Stack>
    <Dialog open={asking} onOpenChange={open => { if (!open && !busy) setAsking(false); }} title={t('ux.setup.replace.title')} footer={<>
      <Button disabled={busy} onClick={() => setAsking(false)}>{t('common.cancel')}</Button>
      <Button variant="primary" disabled={busy} disabledReason={t('alpha7.copy.inProgress')} onClick={() => void replace()}>{t('ux.setup.replace.now')}</Button>
    </>}>
      <p className="text-warn">{t('ux.setup.replace.warn')}</p>
      <p className="ux-small mt-3">{t('ux.setup.replace.how')}</p>
    </Dialog>
  </>;
}

export default function SetupPages() {
  const path = useLocation().pathname;
  if (path.endsWith('/storage')) return <Storage />;
  if (path.endsWith('/link')) return <Link />;
  return <Steps />;
}
