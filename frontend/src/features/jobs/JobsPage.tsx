import { useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { useMutation } from '@tanstack/react-query';
import { Check, CircleHelp, Clock, Hourglass, TriangleAlert, X, type LucideIcon } from 'lucide-react';
import { Actions, BackLink, ButtonLink, Card, Grid, PageHead, Row, Rows, Section, TextButton } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Spinner } from '@/components/ui/layout';
import { ElapsedTime } from '@/components/ElapsedTime';
import { StateCard } from '@/components/StateCard';
import { ChangesHead } from '@/features/changes/ChangesHead';
import { api, ApiError, describeError } from '@/lib/api';
import { forgetSaveJob, pendingSaveJobs, savedResult } from '@/lib/save-job';
import { useNow } from '@/lib/now';
import { daysAgo, sinceText, whenLabel, whenText } from '@/lib/when';
import { t } from '@/i18n';
import { useOperatingState, type WorkJob } from './state';

const jobNames: Array<[string, string]> = [
  ['portable/export', 'work.export'],
  ['portable/preview', 'work.importPreview'],
  ['title-import/', 'work.titleImport'],
  ['title-sync/', 'work.titleSync'],
  ['catalogs/classes/', 'work.catalogClasses'],
  ['catalogs/', 'work.catalogCare'],
  ['history/retention/', 'work.retention'],
  ['history/', 'work.history'],
  ['registry/freshness', 'work.freshness'],
  ['registry/', 'work.draft'],
  ['diagnostics/', 'work.diagnostics'],
];

function jobName(path: string): string {
  return t(jobNames.find(([prefix]) => path.startsWith(prefix))?.[1] ?? 'work.job');
}

const failureReasons = new Map(Object.entries({
  active_revision_conflict: 'work.error.registryChanged',
  catalog_content_conflict: 'work.error.catalogChanged',
  catalog_definition_conflict: 'work.error.catalogChanged',
  catalog_cleanup_conflict: 'work.error.catalogChanged',
  catalog_migration_conflict: 'work.error.catalogChanged',
  title_sync_plan_conflict: 'work.error.titlePlanChanged',
  title_sync_mapping_conflict: 'work.error.titleMappingChanged',
  work_worker_failed: 'work.error.workerFailed',
  persistence_unavailable: 'work.error.persistence',
  invalid_request: 'work.error.invalidRequest',
}));
/** Why it failed, in words. The code stands under the technical details of the job. */
const reasonOf = (job: WorkJob) => t(job.failure_reason === 'database_address_refused' ? 'codes.database_address_refused' : failureReasons.get(job.error ?? '') ?? 'work.jobFailed');

const open = (job: WorkJob) => job.phase === 'waiting' || job.phase === 'running';
const committing = (job: WorkJob) => job.phase === 'running' && job.cancellable === false;
/** These only look at something; the others write while they run. */
const onlyChecks = (path: string) => /preview|validate|export|diagnostics|freshness/.test(path);
const jobPage = (id: string) => `/jobs/${encodeURIComponent(id)}`;

const icons: Record<WorkJob['phase'], LucideIcon> = { waiting: Hourglass, running: Clock, finished: Check, failed: TriangleAlert, cancelled: X };
const titleOf = (job: WorkJob) => t(`ux.jobs.title.${committing(job) ? 'committing' : job.phase}`, { name: jobName(job.path) });

const endOf = (job: WorkJob) => Date.parse(job.updated_at ?? job.created_at);
const since = (job: WorkJob, now: number) => t('ux.jobs.since', { time: daysAgo(job.created_at, now) === 0 ? whenLabel(job.created_at, now) : sinceText(job.created_at, now) });

function ended(job: WorkJob, now: number): string {
  const end = endOf(job);
  const seconds = Math.max(1, Math.round((end - Date.parse(job.created_at)) / 1000));
  const time = whenLabel(end, now);
  if (!job.updated_at) return t('ux.jobs.at', { time });
  return seconds < 90 ? t('ux.jobs.after', { time, seconds }) : t('ux.jobs.afterMinutes', { time, minutes: Math.round(seconds / 60) });
}

/** Failures of the same kind for the same reason. A job of its own keeps its own line. */
const alike = (job: WorkJob, jobs: WorkJob[]) => job.phase !== 'failed' ? [job]
  : jobs.filter(other => other.phase === 'failed' && jobName(other.path) === jobName(job.path) && reasonOf(other) === reasonOf(job)).sort((a, b) => endOf(b) - endOf(a));

function JobRow({ job, more, now }: { job: WorkJob; more: number; now: number }) {
  return <Row icon={icons[job.phase]} title={titleOf(job)} to={jobPage(job.id)}
    sub={open(job) ? since(job, now) : <>{more > 1 ? t('ux.jobs.times', { count: more, when: whenText(endOf(job), now) }) : ended(job, now)}{job.phase === 'failed' && <> · <span>{reasonOf(job)}</span></>}</>} />;
}

/** A save the browser sent and never heard back about: ask for its result, never send it again. */
function Unclear({ id }: { id: string }) {
  const result = useMutation({ mutationFn: () => savedResult<{ revision: number }>(id), onSuccess: () => forgetSaveJob(id) });
  const navigate = useNavigate();
  const gone = result.error instanceof ApiError && result.error.status === 404;
  return <>
    <PageHead title={t('ux.jobs.unclear')} sub={t('ux.jobs.unclear.sub')} />
    <Card>
      {result.data && <p role="status">{t('work.saveRevision', { revision: result.data.revision })}</p>}
      {result.isError && <p role="alert">{gone ? t('ux.jobs.unclear.gone') : describeError(result.error)}</p>}
      {!result.data && !result.isError && <p>{t('ux.jobs.unclear.text')}</p>}
      <Actions>
        <Button onClick={() => { if (result.data || result.isError) forgetSaveJob(id); void navigate('/jobs'); }}>{t('work.dismiss')}</Button>
        {!result.data && <Button variant="primary" disabled={result.isPending} onClick={() => result.mutate()}>{t('ux.jobs.check')}</Button>}
      </Actions>
    </Card>
  </>;
}

function Detail({ job, same, available, refetch, checking }: { job: WorkJob; same: WorkJob[]; available: boolean; refetch: () => void; checking: boolean }) {
  const navigate = useNavigate();
  const [asking, setAsking] = useState(false); const now = useNow(10_000);
  const remove = useMutation({
    mutationFn: async () => { for (const item of same) await api(`work/jobs/${item.id}`, { method: 'DELETE' }); },
    onSuccess: () => { setAsking(false); void navigate('/jobs'); },
    onSettled: () => refetch(),
  });
  const running = open(job);
  const cancellable = job.cancellable ?? running;
  const check = onlyChecks(job.path);
  return <>
    <PageHead title={titleOf(job)} sub={running ? since(job, now) : same.length > 1 ? t('ux.jobs.times', { count: same.length, when: whenText(endOf(job), now) }) : ended(job, now)} />
    <Card>
      {running && <p><ElapsedTime since={Date.parse(job.created_at)} /></p>}
      {running && <p>{t(check ? 'ux.jobs.stays' : 'ux.jobs.goesOn')}</p>}
      {job.phase === 'failed' && <>
        <p>{reasonOf(job)}</p>
        {onlyChecks(job.path) && <p>{t('ux.jobs.onlyCheck')}</p>}
        <details><summary className="cursor-pointer text-sm text-muted">{t('alpha7.contract.advanced')}</summary>
          <ul className="mt-2 grid gap-1 text-sm">{same.map(item => <li key={item.id}>{whenLabel(endOf(item), now)}{item.failure_reason && ` · ${t('work.error.code', { code: item.failure_reason })}`}</li>)}</ul></details>
      </>}
      {job.phase === 'finished' && <p>{t('ux.jobs.done')}</p>}
      {job.phase === 'cancelled' && <p>{t('ux.jobs.stopped')}</p>}
      {remove.isError && <p role="alert">{describeError(remove.error)}</p>}
      <Actions>
        {job.phase === 'failed'
          ? <Button disabled={remove.isPending || !available} onClick={() => remove.mutate()}>{same.length > 1 ? t('ux.jobs.dismissAll', { count: same.length }) : t('work.dismiss')}</Button>
          : <ButtonLink to="/jobs">{t(running ? 'work.dismiss' : 'ux.jobs.back')}</ButtonLink>}
        {running && cancellable && <Button disabled={remove.isPending || !available} onClick={() => setAsking(true)}>{t(check ? 'ux.jobs.stopCheck' : 'ux.jobs.stopJob')}</Button>}
        {running && <Button variant="primary" disabled={checking} onClick={refetch}>{t('ux.jobs.check')}</Button>}
      </Actions>
    </Card>
    <Dialog open={asking} onOpenChange={setAsking} title={t(check ? 'ux.jobs.stopCheck.title' : 'ux.jobs.stopJob.title')} footer={<>
      <Button disabled={remove.isPending} onClick={() => setAsking(false)}>{t('common.cancel')}</Button>
      <Button variant="primary" disabled={remove.isPending} onClick={() => remove.mutate()}>{t(check ? 'ux.jobs.stopCheck.yes' : 'ux.jobs.stopJob.yes')}</Button>
    </>}>
      <p>{t(check ? 'ux.jobs.stopCheck.text' : 'ux.jobs.stopJob.text')}</p>
    </Dialog>
  </>;
}

/** What runs, what waits and how it ended; one page per job. */
export default function JobsPage() {
  const { jobId } = useParams(); const now = useNow(10_000);
  const query = useOperatingState({ watch: true });
  const work = query.data?.work;
  const jobs = work?.jobs ?? [];
  const unclear = work?.available ? pendingSaveJobs().filter(id => !jobs.some(job => job.id === id)) : [];
  const unavailable = query.isError || !!query.data && !work?.available;
  const refetch = () => void query.refetch();

  if (jobId) {
    const job = jobs.find(item => item.id === jobId);
    return <>
      <BackLink to="/jobs">{t('ux.changes.tab.jobs')}</BackLink>
      {job ? <Detail job={job} same={alike(job, jobs)} available={!!work?.available} refetch={refetch} checking={query.isFetching} />
        : pendingSaveJobs().includes(jobId) ? <Unclear id={jobId} />
          : query.isPending ? <Card><Spinner /></Card>
            : <StateCard title={t('ux.jobs.gone')} text={unavailable ? t('work.unavailable') : t('ux.jobs.gone.text')}><ButtonLink primary to="/jobs">{t('ux.jobs.back')}</ButtonLink></StateCard>}
    </>;
  }

  const running = jobs.filter(open);
  const over = jobs.filter(job => !open(job) && alike(job, jobs)[0] === job).sort((a, b) => endOf(b) - endOf(a));
  return <>
    <ChangesHead current="jobs" />
    {unavailable && <p role="status">{t('work.unavailable')}</p>}
    {query.isPending && <Card><Spinner /></Card>}
    {work?.available && !jobs.length && !unclear.length && <Card><p>{t('work.empty')}</p></Card>}
    {!!(jobs.length || unclear.length) && <Grid>
      <Section title={t('ux.jobs.open')}>
        {running.length || unclear.length ? <Rows>
          {running.map(job => <JobRow key={job.id} job={job} more={1} now={now} />)}
          {unclear.map(id => <Row key={id} icon={CircleHelp} title={t('ux.jobs.unclear')} sub={t('ux.jobs.unclear.sub')} to={jobPage(id)} />)}
        </Rows> : <Card><p>{t('ux.jobs.nothingOpen')}</p></Card>}
      </Section>
      <Section title={t('ux.jobs.over')}>
        {over.length ? <Rows>{over.map(job => <JobRow key={job.id} job={job} more={alike(job, jobs).length} now={now} />)}</Rows> : <Card><p>{t('ux.jobs.nothingOver')}</p></Card>}
      </Section>
    </Grid>}
    {!query.isPending && <div className="mt-3"><TextButton disabled={query.isFetching} onClick={refetch}>{t('work.refresh')}</TextButton></div>}
  </>;
}
