import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { t } from '@/i18n';
import { api, ApiError } from '@/lib/api';
import AccessPage from './AccessPage';
import type { Mode, Overview } from './server';

vi.mock('@/lib/api', async original => ({ ...await original<typeof import('@/lib/api')>(), api: vi.fn() }));

// An obviously invented value; the real key only ever comes from the server.
const NEW_KEY = 'example-key-shown-once';
const overview = (mode: Mode = 'switch'): Overview => ({
  revision: 1, versions: [], library: { tools: [], recipes: [] }, contracts: [], sources: [], drafts: [], pending: [], budget: { limit: 20, used: 3, next_at: null },
  access: [{ name: 'cli', mode: 'off', issued: false, issued_at: null, overlap_until: null }, { name: 'mcp', mode, issued: mode !== 'off', issued_at: null, overlap_until: null }],
});

type Call = { action: string; body: Record<string, unknown> };
function server(answers: Record<string, unknown>) {
  const calls: Call[] = [];
  vi.mocked(api).mockImplementation(async (path: string, options?: { body?: unknown }) => {
    const action = path.split('/').pop()!;
    calls.push({ action, body: (options?.body ?? {}) as Record<string, unknown> });
    const answer = answers[action];
    if (answer instanceof Error) throw answer;
    return answer as never;
  });
  return calls;
}
function open(path: string) {
  const client = new QueryClient();
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Routes>
    <Route path="/settings/keys/:access?" element={<AccessPage />} />
  </Routes></MemoryRouter></QueryClientProvider>);
  return client;
}
const writes = (calls: Call[]) => calls.filter(call => call.action !== 'list');

// Braces matter: a function returned from beforeEach would be called as cleanup.
beforeEach(() => { vi.mocked(api).mockReset(); });

describe('accesses', () => {
  it('lists both accesses with what they may do and the shared limit', async () => {
    server({ list: overview() });
    open('/settings/keys');
    expect(await screen.findByRole('link', { name: /KI-Verbindung/ })).toHaveTextContent(t('ux.access.ai.switch'));
    expect(screen.getByRole('link', { name: /Kommandozeile/ })).toHaveTextContent(t('ux.access.row.off'));
    expect(screen.getByRole('heading', { name: '20 Änderungen pro Stunde' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: new RegExp(t('ux.access.roles')) })).toHaveAttribute('href', '/settings/keys/all');
  });

  it.each([['ux.access.brake.now', 'off', 'ux.access.done.off'], ['ux.access.done.prepare', 'prepare', 'ux.access.done.prepare']])(
    'the emergency brake "%s" asks for %s once and says what the server confirmed', async (button, mode, done) => {
      const user = userEvent.setup();
      const calls = server({ list: overview(), access: { name: 'mcp', mode, token: null, overlap_until: null } });
      open('/settings/keys/mcp');
      await user.click(await screen.findByRole('button', { name: t('ux.access.brake') }));
      await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: t(button) }));
      expect(await screen.findByRole('heading', { level: 1, name: t(done) })).toBeInTheDocument();
      expect(writes(calls)).toEqual([{ action: 'access', body: { name: 'mcp', mode } }]);
    });

  it('a new key appears once, hidden, and nowhere else', async () => {
    const user = userEvent.setup();
    const calls = server({ list: overview(), access: { name: 'mcp', mode: 'switch', token: NEW_KEY, overlap_until: null } });
    const client = open('/settings/keys/mcp');
    await user.click(await screen.findByRole('button', { name: t('ux.access.renew') }));
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: t('ux.access.renew.confirm') }));
    const field = await screen.findByLabelText(t('ux.access.once.field'));
    expect(field).toHaveAttribute('type', 'password');
    expect(field).toHaveValue(NEW_KEY);
    expect(writes(calls)).toEqual([{ action: 'access', body: { name: 'mcp', mode: 'switch', rotate: true, overlap_minutes: 0 } }]);
    expect(JSON.stringify(client.getQueryCache().getAll().map(query => query.state.data))).not.toContain(NEW_KEY);
    await user.click(screen.getByRole('button', { name: t('ux.access.once.done') }));
    expect(screen.queryByDisplayValue(NEW_KEY)).not.toBeInTheDocument();
    expect(document.body.innerHTML).not.toContain(NEW_KEY);
  });

  it('a lost answer is not repeated on its own', async () => {
    const user = userEvent.setup();
    const calls = server({ list: overview(), access: new ApiError(500, 'internal_error', [], 'Keine Antwort.') });
    open('/settings/keys/mcp');
    await user.click(await screen.findByRole('button', { name: t('ux.access.renew') }));
    await user.selectOptions(within(screen.getByRole('alertdialog')).getByRole('combobox'), '15');
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: t('ux.access.renew.confirm') }));
    expect(await screen.findByText(/nicht sicher/)).toBeInTheDocument();
    expect(writes(calls)).toEqual([{ action: 'access', body: { name: 'mcp', mode: 'switch', rotate: true, overlap_minutes: 15 } }]);
  });

  it('a locked access gets a new key with the chosen rights', async () => {
    const user = userEvent.setup();
    const calls = server({ list: overview('off'), access: { name: 'mcp', mode: 'prepare', token: NEW_KEY, overlap_until: null } });
    open('/settings/keys/mcp');
    await user.click(await screen.findByRole('button', { name: t('ux.access.create') }));
    await user.click(within(screen.getByRole('alertdialog')).getByRole('radio', { name: t('ux.access.row.prepare') }));
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: t('ux.access.create') }));
    expect(await screen.findByLabelText(t('ux.access.once.field'))).toHaveValue(NEW_KEY);
    expect(writes(calls)).toEqual([{ action: 'access', body: { name: 'mcp', mode: 'prepare', rotate: true, overlap_minutes: 0 } }]);
  });

  it('changes the rights without a new key', async () => {
    const user = userEvent.setup();
    const calls = server({ list: overview('read'), access: { name: 'mcp', mode: 'switch', token: null, overlap_until: null } });
    open('/settings/keys/mcp');
    await user.click(await screen.findByRole('button', { name: t('ux.access.rights') }));
    const dialog = within(screen.getByRole('alertdialog'));
    expect(dialog.getByRole('button', { name: t('ux.access.rights') })).toBeDisabled();
    await user.click(dialog.getByRole('radio', { name: t('ux.access.row.switch') }));
    await user.click(dialog.getByRole('button', { name: t('ux.access.rights') }));
    await vi.waitFor(() => expect(writes(calls)).toEqual([{ action: 'access', body: { name: 'mcp', mode: 'switch' } }]));
  });

  it('checks the limit before it asks, then sends only the number', async () => {
    const user = userEvent.setup();
    const calls = server({ list: overview(), policy: { ids: [], limit: 30 } });
    open('/settings/keys/limit');
    const field = await screen.findByLabelText(t('ux.access.limit.field'));
    await user.clear(field);
    await user.type(field, '0');
    await user.click(screen.getByRole('button', { name: t('ux.access.limit.check') }));
    expect(screen.getByRole('alert')).toHaveTextContent(t('ux.access.limit.range'));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    await user.clear(field);
    await user.type(field, '30');
    await user.click(screen.getByRole('button', { name: t('ux.access.limit.check') }));
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: t('ux.access.limit.save') }));
    expect(await screen.findByText(t('ux.access.limit.saved'))).toBeInTheDocument();
    expect(writes(calls)).toEqual([{ action: 'policy', body: { limit: 30 } }]);
  });
});
