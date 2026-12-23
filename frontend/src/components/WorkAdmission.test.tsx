import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { expect, it } from 'vitest';
import { ActionCancelled } from '@/lib/api';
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
