import { t } from '@/i18n';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { expect, it } from 'vitest';
import { ActionCancelled, api } from '@/lib/api';
import { Route, Routes } from 'react-router';
import JobsPage from '@/features/jobs/JobsPage';
import { validateConfig } from '@/lib/queries';
import { installFakeApi, reply, sampleConfig } from '../../test/fakeApi';
import { wrap } from '../../test/harness';

const jobId = '00000000-0000-4000-8000-000000000180';
const result = new RegExp(`^work/jobs/${jobId}/result$`);

function Validation() {
  const [outcome, setOutcome] = useState('');
  return <>
    <button onClick={() => {
      void validateConfig(sampleConfig(), true).then(() => setOutcome('Geprüft'), error => {
        setOutcome(error instanceof ActionCancelled ? 'Abgebrochen' : 'Fehlgeschlagen');
      });
    }}>Prüfen</button>
    <output>{outcome}</output>
  </>;
}

function mount() {
  const fake = installFakeApi();
  const path = `work/jobs/${jobId}`;
  fake.routes.push({ match: /^registry\/validate$/, respond: () => new Response(
    JSON.stringify({ id: jobId, phase: 'waiting' }),
    { status: 202, headers: { Location: path, 'Preference-Applied': 'respond-async' } },
  ) });
  wrap(<Validation />);
  return fake;
}

it('waits for the persisted result without a load dialog or a second validation request', async () => {
  const fake = mount();
  let polls = 0;
  fake.routes.push({ match: result, respond: () => ++polls < 2
    ? reply(202, { phase: 'waiting' }) : reply(200, { valid: true, issues: [] }) });
  await userEvent.setup().click(screen.getByRole('button', { name: 'Prüfen' }));
  await waitFor(() => expect(polls).toBe(1));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  expect(await screen.findByText('Geprüft', undefined, { timeout: 3000 })).toBeVisible();
  expect(fake.calls.filter(call => call.path === 'registry/validate')).toHaveLength(1);
  expect(fake.calls.some(call => call.path.startsWith('operations/wait'))).toBe(false);
});

const jobs = () => <Routes>{['/', '/jobs', '/jobs/:jobId'].map(path => <Route key={path} path={path} element={<JobsPage />} />)}</Routes>;

it('shows the failure reason and lets you dismiss the finished failure', async () => {
  const fake = installFakeApi();
  let dismissed = false;
  fake.routes.push({ match: /^system\/state$/, respond: () => reply(200, {
    work: { available: true, jobs: dismissed ? [] : [{
      id: jobId, path: 'catalogs/care/write', phase: 'failed', cancellable: false,
      created_at: '2026-01-01T12:00:00+00:00', error: 'catalog_content_conflict', status: 409,
    }] },
  }) });
  fake.routes.push({ match: new RegExp(`^work/jobs/${jobId}$`), respond: () => {
    dismissed = true;
    return new Response(null, { status: 204 });
  } });
  wrap(jobs());
  expect(await screen.findByText('Der Katalog wurde zwischenzeitlich geändert.')).toBeVisible();
  // #323: the row leads to the page of the job, which holds the actions.
  const user = userEvent.setup();
  await user.click(screen.getByRole('link', { name: /Nicht geklappt: Katalog bearbeiten/ }));
  await user.click(await screen.findByRole('button', { name: 'Ausblenden' }));
  expect(await screen.findByText('Es gibt keine Aufträge.')).toBeVisible();
  expect(fake.calls.some(call => call.path === `work/jobs/${jobId}` && call.method === 'DELETE')).toBe(true);
});

it('sums up equal failures, names the day and keeps codes under the details (#345)', async () => {
  const fake = installFakeApi(); const now = Date.now(); const hour = 3_600_000;
  const gone = new Set<string>();
  const failed = (id: string, path: string, ago: number, reason: string) => ({ id, path, phase: 'failed', cancellable: false, created_at: new Date(now - ago - 5_000).toISOString(), updated_at: new Date(now - ago).toISOString(), error: 'work_worker_failed', status: null, failure_reason: reason });
  const list = [...Array.from({ length: 50 }, (_, index) => failed(`check-${index}`, 'history/changes', 24 * hour + index * 60_000, `exit_${index}`)), failed('other', 'portable/export', 72 * hour, 'exit_1')];
  fake.routes.push({ match: /^system\/state$/, respond: () => reply(200, { work: { available: true, jobs: list.filter(job => !gone.has(job.id)) } }) },
    { match: /^work\/jobs\/[^/]+$/, method: 'DELETE', respond: path => { gone.add(String(path).split('/').at(-1)!); return new Response(null, { status: 204 }); } });
  wrap(jobs()); const user = userEvent.setup();
  const row = await screen.findByRole('link', { name: /Nicht geklappt: Verlauf/ });
  expect(row).toHaveTextContent(/50-mal, zuletzt gestern um \d\d:\d\d Uhr · Der Verarbeiter ist ausgefallen\./);
  expect(screen.getAllByRole('link', { name: /Nicht geklappt/ })).toHaveLength(2);
  expect(screen.getByRole('link', { name: new RegExp(`Nicht geklappt: ${t('work.export')}`) })).toHaveTextContent(/\d+\. \S+ · \d\d:\d\d Uhr/);
  expect(document.body).not.toHaveTextContent(/exit_|Fehlercode/);
  await user.click(row);
  expect(await screen.findByText(/Fehlercode exit_0\./)).not.toBeVisible();
  await user.click(screen.getByText('Technische Details')); expect(screen.getByText(/Fehlercode exit_0\./)).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Alle 50 ausblenden' }));
  await waitFor(() => expect(gone.size).toBe(50));
  expect(await screen.findAllByRole('link', { name: /Nicht geklappt/ })).toHaveLength(1);
});

it('shows elapsed time for queued and running work', async () => {
  const fake = installFakeApi();
  const started = Date.now();
  fake.routes.push({ match: /^system\/state$/, respond: () => reply(200, {
    work: { available: true, jobs: [
      { id: jobId, path: 'catalogs/care/write', phase: 'waiting', created_at: new Date(started - 60_000).toISOString() },
      { id: 'running', path: 'title-sync/preview', phase: 'running', created_at: new Date(started - 10_000).toISOString() },
      { id: 'failed', path: 'portable/preview', phase: 'failed', created_at: new Date(started).toISOString() },
    ] },
  }) });
  wrap(jobs());
  // #323: the list names the start, the page of a job counts the time.
  const user = userEvent.setup();
  expect(await screen.findAllByText(/^Seit \d\d:\d\d Uhr$/)).toHaveLength(2);
  await user.click(screen.getByRole('link', { name: /Wartet: Katalog bearbeiten/ }));
  expect(await screen.findByRole('timer')).toHaveTextContent(/Sekunden seit dem Start: 6\d/);
  await user.click(screen.getByRole('link', { name: 'Aufträge' }));
  await user.click(await screen.findByRole('link', { name: /Läuft: Titel abgleichen/ }));
  expect(await screen.findByRole('timer')).toHaveTextContent(/Sekunden seit dem Start: 1\d/);
});

it('ends the request on server cancellation without sending the action again', async () => {
  const fake = mount();
  fake.routes.push({ match: result, respond: () => reply(409, { error: 'work_cancelled' }) });
  await userEvent.setup().click(screen.getByRole('button', { name: 'Prüfen' }));
  expect(await screen.findByText('Abgebrochen')).toBeVisible();
  expect(fake.calls.filter(call => call.path === 'registry/validate')).toHaveLength(1);
});

const accepted = () => new Response(JSON.stringify({ id: jobId, phase: 'waiting' }), { status: 202, headers: { Location: `work/jobs/${jobId}`, 'Preference-Applied': 'respond-async' } });
const pending = (applied: string) => new Response(JSON.stringify({ phase: 'running' }), { status: 202, headers: { 'Preference-Applied': applied } });

it('asks again at once when the server already waited, and never sooner than a second otherwise', async () => {
  const fake = installFakeApi(); let polls = 0;
  fake.routes.push({ match: /^history\/changes/, respond: accepted }, { match: result, respond: () => ++polls < 4 ? pending('respond-async, wait=5') : reply(200, { ok: true }) });
  const begun = performance.now();
  await expect(api('history/changes?contract_id=synthetic')).resolves.toEqual({ ok: true });
  expect(performance.now() - begun).toBeLessThan(900);
  const wish = fake.fetch.mock.calls.filter(([url]) => String(url).endsWith('/result')).map(([, init]) => (init as RequestInit & { headers: Record<string, string> }).headers.Prefer);
  expect(new Set(wish)).toEqual(new Set(['respond-async, wait=5']));
});

it('ends the job of a read nobody waits for, but never a change', async () => {
  for (const method of ['GET', 'POST']) {
    const fake = installFakeApi(); const stop = new AbortController();
    fake.routes.push({ match: /^synthetic$/, respond: accepted }, { match: result, respond: () => pending('respond-async') }, { match: new RegExp(`^work/jobs/${jobId}$`), method: 'DELETE', respond: () => new Response(null, { status: 204 }) });
    const call = api('synthetic', { method, signal: stop.signal }); const ended = expect(call).rejects.toThrow();
    await waitFor(() => expect(fake.calls.some(item => item.path.endsWith('/result'))).toBe(true));
    stop.abort(); await ended;
    await new Promise(resolve => setTimeout(resolve, 20));
    expect(fake.calls.filter(item => item.method === 'DELETE')).toHaveLength(method === 'GET' ? 1 : 0);
  }
});
