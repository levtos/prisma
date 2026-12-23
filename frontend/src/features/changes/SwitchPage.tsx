import { useRef, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import { useQuery } from '@tanstack/react-query';
import { Actions, BackLink, ButtonLink, Card, Grid, Hero, PageHead, Row, Rows, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Notice, Spinner } from '@/components/ui/layout';
import { typeCatalog } from '@/features/authoring/catalog';
import { str } from '@/features/authoring/model';
import { consumersOfContract } from '@/features/authoring/usage';
import { contractTitle } from '@/features/contracts/presentation';
import { ActivateDialog } from '@/features/registry/ActivationDialogs';
import { IssueList } from '@/features/registry/IssueList';
import { t } from '@/i18n';
import { ApiError, describeError } from '@/lib/api';
import { uuid } from '@/lib/uuid';
import { useActiveRevision, useCapabilities, useDraftMutations, useRevisions, validateConfig } from '@/lib/queries';
import type { Draft, ValidationResult } from '@/lib/types';
import { contractsOf, editions, withContract } from './history';
import { extensions } from './library';
import { targetOf, useHistoryOf, type Kind } from './ObjectVersions';
import { ChangeRows } from './DraftView';
import { objectPage } from './VersionsHome';
import { changeLines } from './words';

interface Plan { plan_id: string; plan_digest: string; verdict: string; effects: { affected: string[]; protected_change?: boolean } }

/** The contract as it was, checked by the server against today's state; the takeover is the usual one. */
function ContractSwitch({ id, number, current, done }: { id: string; number: number; current: number | undefined; done: () => void }) {
  const revisions = useRevisions();
  const active = useActiveRevision();
  const caps = useCapabilities();
  const { create } = useDraftMutations();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState('');
  const config = active.data?.config;
  const edition = editions(revisions.data ?? [], id).find(item => item.number === number);
  const candidate = config && edition ? withContract(config, edition.row) : null;
  const check = useQuery({
    queryKey: ['changes', 'switch', id, number, active.data?.revision], enabled: !!candidate, retry: false,
    queryFn: async (): Promise<ValidationResult> => {
      try { return await validateConfig(candidate!, true); }
      catch (failure) { if (failure instanceof ApiError && failure.kind === 'validation') return { valid: false, issues: failure.issues } as ValidationResult; throw failure; }
    },
  });
  if (revisions.isPending || active.isPending) return <Card><Spinner /></Card>;
  if (!candidate || !config) return <Card><p>{t('ux.changes.versions.gone')}</p></Card>;
  const lines = changeLines(config, candidate, typeCatalog(caps.data, config));
  const name = contractTitle(contractsOf(config).find(row => str(row.contract_id) === id), id);
  const switchNow = async () => {
    setError('');
    try { setDraft(await create.mutateAsync({ config: candidate, expected_active_revision: active.data!.revision, display_name: t('ux.changes.switch.draftName', { name, number }) })); }
    catch (failure) { setError(describeError(failure)); }
  };
  return <Grid>
    <Stack>
      <Card>
        {lines.length ? <ChangeRows lines={[{ key: 'step', title: t('ux.changes.switch.step', { from: current ?? '–', to: number }), sub: '', kind: 'changed' }, ...lines]} linked={false} /> : <p>{t('ux.changes.compare.same')}</p>}
        {check.isPending ? <Spinner label={t('alpha7.draft.checking')} /> : check.isError ? <Notice tone="bad">{describeError(check.error)}</Notice>
          : check.data.valid ? <p className="text-ok">{t('ux.changes.switch.passed')}</p> : <><Notice tone="bad">{t('ux.changes.switch.failed')}</Notice><IssueList issues={check.data.issues} config={candidate} /></>}
        {error && <Notice tone="bad">{error}</Notice>}
        <Actions><Button onClick={done}>{t('common.cancel')}</Button><Button variant="primary" disabled={!check.data?.valid || !lines.length || create.isPending} disabledReason={t('ux.changes.switch.notReady')} onClick={() => void switchNow()}>{t('ux.changes.switch.now')}</Button></Actions>
      </Card>
    </Stack>
    <Stack><Rows>
      <Row title={name} sub={t('ux.changes.switch.restarts')} to={`/contracts/view/${encodeURIComponent(id)}`} />
      {consumersOfContract(config, id).map(user => <Row key={user} title={contractTitle(contractsOf(config).find(row => row.contract_id === user), user)} sub={t('ux.changes.switch.reads')} to={`/contracts/view/${encodeURIComponent(user)}`} />)}
    </Rows></Stack>
    {draft && <ActivateDialog draft={draft} open onOpenChange={open => { if (!open) { setDraft(null); done(); } }} plain={<ChangeRows lines={lines} linked={false} />} />}
  </Grid>;
}

/** A tool or blueprint version: the server shows who is affected before anything changes. */
function ExtensionSwitch({ kind, id, number, current, done }: { kind: 'tool' | 'blueprint'; id: string; number: number; current: number | undefined; done: () => void }) {
  const active = useActiveRevision();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [finished, setFinished] = useState<string>();
  const request = useRef(uuid());
  const plan = useQuery({ queryKey: ['extensions', 'plan', kind, id, number, active.data?.revision], enabled: active.isSuccess && !finished, retry: false, staleTime: Infinity,
    queryFn: () => extensions<Plan>('preview', { target: targetOf(kind, id, number) }) });
  const contracts = contractsOf(active.data?.config);
  if (finished) return <Card><p role="status">{t(finished)}</p><div><ButtonLink primary to={objectPage(kind, id)}>{t('ux.changes.switch.back')}</ButtonLink></div></Card>;
  if (plan.isError) return <Card><Notice tone="bad">{describeError(plan.error)}</Notice><div><Button onClick={done}>{t('common.cancel')}</Button></div></Card>;
  if (!plan.data) return <Card><Spinner label={t('alpha7.draft.checking')} /></Card>;
  const green = plan.data.verdict === 'green';
  const switchNow = async () => {
    setBusy(true); setError('');
    try {
      const result = await extensions<{ pending_id?: string }>('rollback', { plan_id: plan.data.plan_id, plan_digest: plan.data.plan_digest, request_id: request.current });
      setFinished(result.pending_id ? 'ux.changes.switch.waiting' : 'ux.changes.switch.done');
    } catch (failure) { setError(describeError(failure)); }
    finally { setBusy(false); }
  };
  return <Grid>
    <Stack>
      <Card>
        <Hero as="h2" sub={t('ux.changes.switch.affected', { count: plan.data.effects.affected.length })}>{t('ux.changes.switch.step', { from: current ?? '–', to: number })}</Hero>
        <p className={green ? 'text-ok' : 'text-warn'}>{t(green ? 'ux.changes.switch.passed' : 'ux.changes.switch.gaps')}</p>
        {plan.data.effects.protected_change && <Notice tone="warn">{t('extensions.protected')}</Notice>}
        {error && <Notice tone="bad">{error}</Notice>}
        <Actions><Button onClick={done}>{t('common.cancel')}</Button><Button variant="primary" disabled={busy} onClick={() => void switchNow()}>{t('ux.changes.switch.now')}</Button></Actions>
      </Card>
    </Stack>
    <Stack>
      {plan.data.effects.affected.length > 0 && <Rows>{plan.data.effects.affected.map(contract => <Row key={contract} title={contractTitle(contracts.find(row => row.contract_id === contract), contract)} sub={t('ux.changes.switch.restarts')} to={`/contracts/view/${encodeURIComponent(contract)}`} />)}</Rows>}
    </Stack>
  </Grid>;
}

export default function SwitchPage() {
  const { kind: asked = '', id = '' } = useParams();
  const kind: Kind = asked === 'tool' || asked === 'blueprint' ? asked : 'contract';
  const [params] = useSearchParams();
  const number = Number(params.get('fassung'));
  const history = useHistoryOf(kind, id);
  const navigate = useNavigate();
  const back = `${objectPage(kind, id)}?fassung=${number}`;
  const current = history.rows.find(row => row.current)?.number;
  return <>
    <BackLink to={`/changes/versions?art=${kind}`}>{t('ux.changes.back.versions')}</BackLink>
    <PageHead title={t('ux.changes.switch.title')} sub={current === undefined ? t('ux.changes.switch.sub') : t('ux.changes.switch.subCurrent', { number: current })} />
    {history.pending ? <Card><Spinner /></Card>
      : kind === 'contract' ? <ContractSwitch id={id} number={number} current={current} done={() => navigate(back)} />
        : <ExtensionSwitch kind={kind} id={id} number={number} current={current} done={() => navigate(back)} />}
  </>;
}
