import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { api, ApiError } from './api';
import { browserSession, reloadAfterRestart } from './browser-session';
import { useProblems } from './queries';
import { ConnectionNotice } from '@/components/ConnectionNotice';
import { t } from '@/i18n';
import { LiveProvider } from './live-context';
import { idleLive } from '../../test/harness';

function visible(value: boolean) {
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: value ? 'visible' : 'hidden' });
  document.dispatchEvent(new Event('visibilitychange'));
}
afterEach(() => { visible(true); browserSession.newDocument(); vi.useRealTimers(); sessionStorage.clear(); });

it.each([401, 403, 200])('sends at most one request after an invalid Ingress response (%i)', async status => {
  vi.useFakeTimers();
  let release!: (response: Response) => void;
  const fetcher = vi.fn(() => new Promise<Response>(resolve => { release = resolve; }));
  vi.stubGlobal('fetch', fetcher);
  const results = Promise.allSettled([api('info'), api('registry/active'), api('registry/drafts', { method: 'POST', body: {} })]);
  await vi.waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1));
  release(new Response(status === 200 ? '<html>Ingress session is not valid</html>' : '{}', { status, headers: { 'Content-Type': status === 200 ? 'text/html' : 'application/json' } }));
  const settled = await results;
  expect(settled.every(result => result.status === 'rejected' && result.reason instanceof ApiError && result.reason.code === 'ingress_session_expired')).toBe(true);
  expect(fetcher).toHaveBeenCalledTimes(1);
  expect(browserSession.getSnapshot().phase).toBe('recovering');
  await expect(api('diagnostics')).rejects.toMatchObject({ code: 'ingress_session_expired' });
  expect(fetcher).toHaveBeenCalledTimes(1);
});

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

it('recovers after the tab returns, refetches reads and never resends interrupted writes', async () => {
  vi.useFakeTimers();
  let release!: (response: Response) => void;
  let valid = true;
  const fetcher = vi.fn((path: string, init?: RequestInit): Promise<Response> => {
    if (init?.method === 'POST') return new Promise(resolve => { release = resolve; });
    if (path === './api/v1/info') return Promise.resolve(valid ? json({ installation_id: 'synthetic' }) : json({}, 403));
    return Promise.resolve(json({ problems: [] }));
  });
  vi.stubGlobal('fetch', fetcher);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } } });
  function Reads() { useProblems(120_000); return null; }
  const view = render(<QueryClientProvider client={client}><LiveProvider store={idleLive()}><ConnectionNotice /><Reads /></LiveProvider></QueryClientProvider>);
  await act(async () => { await vi.advanceTimersByTimeAsync(10); });
  expect(fetcher.mock.calls.filter(([url]) => url.endsWith('/diagnostics/problems'))).toHaveLength(1);
  const writes = Promise.allSettled([
    api('registry/objects/contract/example/save', { method: 'POST', body: { request_id: 'synthetic-write' } }),
    api('registry/objects/contract/queued/save', { method: 'POST', body: { request_id: 'synthetic-queued' } }),
  ]);
  await vi.waitFor(() => expect(release).toBeTypeOf('function'));
  await act(async () => {
    visible(false);
    valid = false;
    release(new Response('<html>synthetic expired session</html>', { headers: { 'Content-Type': 'text/html' } }));
    const outcomes = await writes;
    expect(outcomes.every(outcome => outcome.status === 'rejected' && outcome.reason instanceof ApiError
      && outcome.reason.code === 'ingress_session_expired')).toBe(true);
    await vi.advanceTimersByTimeAsync(60_000);
  });
  expect(browserSession.getSnapshot()).toMatchObject({ phase: 'recovering', visible: false });
  const probes = () => fetcher.mock.calls.filter(([url, request]) => url.endsWith('/info') && request?.cache === 'no-store');
  expect(probes()).toHaveLength(0);

  await act(async () => { visible(true); await vi.advanceTimersByTimeAsync(10); });
  expect(probes()).toHaveLength(1);
  expect(screen.getByText(t('b39.connection.recovering'))).toBeVisible();
  expect(screen.queryByRole('button', { name: t('b22.connection.reload') })).not.toBeInTheDocument();

  valid = true;
  await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
  expect(browserSession.getSnapshot()).toMatchObject({ phase: 'ready', blocked: false });
  expect(screen.queryByText(t('b39.connection.recovering'))).not.toBeInTheDocument();
  expect(fetcher.mock.calls.filter(([url]) => url.endsWith('/diagnostics/problems'))).toHaveLength(2);
  expect(fetcher.mock.calls.filter(([, request]) => request?.method === 'POST').map(([url]) => url))
    .toEqual(['./api/v1/registry/objects/contract/example/save']);
  view.unmount(); client.clear();
});

it('offers a manual reload only after the recovery window expires', async () => {
  vi.useFakeTimers();
  const fetcher = vi.fn(async () => json({}, 401));
  vi.stubGlobal('fetch', fetcher);
  const client = new QueryClient();
  const view = render(<QueryClientProvider client={client}><ConnectionNotice /></QueryClientProvider>);
  await act(async () => {
    await expect(api('info')).rejects.toMatchObject({ code: 'ingress_session_expired' });
    await vi.advanceTimersByTimeAsync(29_500);
  });
  expect(screen.queryByRole('button', { name: t('b22.connection.reload') })).not.toBeInTheDocument();
  await act(async () => { await vi.advanceTimersByTimeAsync(501); });
  expect(screen.getByRole('button', { name: t('b22.connection.reload') })).toBeVisible();
  expect(browserSession.getSnapshot().phase).toBe('reload');
  const sent = fetcher.mock.calls.length;
  expect(sent).toBeGreaterThan(2);
  await act(async () => { await vi.advanceTimersByTimeAsync(30_000); });
  expect(fetcher).toHaveBeenCalledTimes(sent);
  view.unmount(); client.clear();
});

it('does not poll a hidden page and resumes only when it becomes visible', async () => {
  vi.useFakeTimers();
  const fetcher = vi.fn(async () => new Response(JSON.stringify({ problems: [] }), { headers: { 'Content-Type': 'application/json' } }));
  vi.stubGlobal('fetch', fetcher);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  function Probe() { useProblems(1000); return null; }
  const view = render(<QueryClientProvider client={client}><Probe /></QueryClientProvider>);
  await act(async () => { await vi.advanceTimersByTimeAsync(1); });
  expect(fetcher).toHaveBeenCalledTimes(1);
  act(() => visible(false));
  const before = fetcher.mock.calls.length;
  await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
  expect(fetcher).toHaveBeenCalledTimes(before);
  act(() => visible(true));
  await act(async () => { await vi.advanceTimersByTimeAsync(1001); });
  expect(fetcher.mock.calls.length).toBeGreaterThan(before);
  view.unmount(); client.clear();
});

it('keeps a queued request off the network while hidden', async () => {
  visible(false);
  const fetcher = vi.fn(async () => new Response('{}', { headers: { 'Content-Type': 'application/json' } }));
  vi.stubGlobal('fetch', fetcher);
  const request = api('info');
  await Promise.resolve(); await Promise.resolve();
  expect(fetcher).not.toHaveBeenCalled();
  visible(true);
  await request;
  expect(fetcher).toHaveBeenCalledTimes(1);
});

it('does not let a response from a previous document expire the new document', async () => {
  let release!: (response: Response) => void;
  const fetcher = vi.fn().mockImplementationOnce(() => new Promise<Response>(resolve => { release = resolve; })).mockResolvedValue(new Response('{}', { headers: { 'Content-Type': 'application/json' } }));
  vi.stubGlobal('fetch', fetcher);
  const old = api('info').catch(error => error);
  await vi.waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1));
  browserSession.newDocument();
  release(new Response('{}', { status: 401 }));
  expect(await old).toMatchObject({ name: 'AbortError' });
  await expect(api('info')).resolves.toEqual({});
  expect(browserSession.getSnapshot().blocked).toBe(false);
});

it('reloads once for a new backend epoch and then requires an explicit reload', () => {
  const reload = vi.fn();
  reloadAfterRestart('synthetic-new-epoch', reload);
  reloadAfterRestart('synthetic-new-epoch', reload);
  expect(reload).toHaveBeenCalledTimes(1);
  expect(browserSession.getSnapshot().blocked).toBe(true);
});
