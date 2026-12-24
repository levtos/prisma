import { Navigate, useLocation, useSearchParams } from 'react-router';
import { ButtonLink, Card, Grid, Hero, PageHead, Row, Rows, Stack, TextLink } from '@/components/ui/blocks';
import { Field, Select } from '@/components/ui/form';
import { Spinner } from '@/components/ui/layout';
import { contractHref } from '@/features/authoring/ObjectReadLinks';
import { contractTitle } from '@/features/contracts/presentation';
import { MachineRestartPanel } from '@/features/contracts/MachineRestartPanel';
import { CalendarCoverageWarnings } from '@/features/sources/CalendarSourceStatus';
import { t } from '@/i18n';
import { useNow } from '@/lib/now';
import { reading, useSearched } from './diagnosis';

/** Error search in one step: which contract, what is wrong, and where the proof is. */
export default function DiagnosePage() {
  const [params] = useSearchParams();
  const { state: back } = useLocation();
  const now = useNow();
  const { active, config, contracts, found, envelope, setContract, hours, setHours } = useSearched();
  // Saved links to a tab of the full view keep working.
  if (params.has('tab')) return <Navigate to={`/settings/diagnostics/all?${params}`} state={back} replace />;
  const id = found?.id ?? '';
  const query = new URLSearchParams({ contract: id });
  const seen = found && envelope ? reading(found.item, envelope, config, now) : null;
  const state = !found ? '' : found.item.enabled === false ? 'off' : !seen ? 'none' : seen.asked.known ? 'fine' : 'missing';
  const reason = !seen ? t('ux.diag.noReport') : seen.reasons.length ? seen.reasons.join(' · ') : seen.asked.known ? t('ux.diag.now', { answer: seen.asked.answer }) : t('ux.diag.noReason');
  return <>
    <PageHead title={t('alpha7.nav.diagnostics')} sub={t('ux.diag.sub')} />
    <CalendarCoverageWarnings />
    {active.isPending ? <Spinner /> : !found ? <Rows><Row title={t('ux.diag.noContract')} /></Rows> : <Grid>
      <Card>
        <Field label={t('ux.diag.contract')}>{props => <Select {...props} value={id} onChange={event => setContract(event.target.value)}>
          {contracts.map(entry => <option key={entry.id} value={entry.id}>{contractTitle(entry.item, entry.id)}</option>)}
        </Select>}</Field>
        <Field label={t('ux.diag.range')} className="mt-3">{props => <Select {...props} value={hours} onChange={event => setHours(event.target.value)}>
          {['24', '168', '720'].map(value => <option key={value} value={value}>{t(`ux.diag.range.${value}`)}</option>)}
        </Select>}</Field>
        <Hero as="h2" className="mt-4">{t(`ux.diag.state.${state}`)}</Hero>
        <p className="mt-1">{reason}</p>
        <div className="ux-actions mt-4"><ButtonLink primary to={`/settings/diagnostics/evidence?${new URLSearchParams({ contract: id, hours })}`}>{t('ux.diag.proof')}</ButtonLink></div>
      </Card>
      <Stack>
        <Rows>
          <Row title={t('ux.diag.why')} to={`${contractHref(id)}?why=1`} />
          <Row title={t('ux.diag.history')} to={`/settings/diagnostics/all?tab=history&${query}`} />
          <Row title={t('ux.diag.run')} to={`/settings/diagnostics/all?tab=diagnosis&${query}`} />
          <Row title={t('ux.diag.stored')} to={`/settings/diagnostics/all?tab=publications&${query}`} />
          <Row title={t('ux.diag.restart')} to={`/settings/diagnostics/restart?${query}`} />
        </Rows>
        {envelope?.state_machine && <MachineRestartPanel contractId={id} row />}
      </Stack>
    </Grid>}
    <Rows className="mt-4"><Row title={t('ux.storage.link')} to="/settings/diagnostics/storage" /></Rows>
    <p className="mt-4"><TextLink to={`/settings/diagnostics/all?tab=state${id ? `&${query}` : ''}`}>{t('ux.settings.details')}</TextLink></p>
  </>;
}
