import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, Outlet, RouterProvider } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { EditorNavigationGuard } from '@/features/authoring/EditorGuard';
import { api } from '@/lib/api';
import outlines from './shipped-outlines.fixture.json';
import ToolFilePage from './ToolFilePage';
import ToolsPage from './ToolsPage';

vi.mock('@/lib/api', async original => ({ ...await original<typeof import('@/lib/api')>(), api: vi.fn() }));

const outline = (name: keyof typeof outlines.files) => ({ ...outlines.files[name], schema: outlines.schemas[outlines.files[name].schema] });
const row = { id: 'brightness', version: 1, name: 'Dunkelheit', digest: 'd', target: 'brightness@1', uses: 0, description: 'Sagt, ob es dunkel ist.' };
const list = { revision: 1, versions: [row], library: { tools: [], recipes: [] }, contracts: [], sources: [{ ref: 'source-a', name: 'Quelle A' }], drafts: [], pending: [], budget: { limit: 20, used: 0, next_at: null } };
const plan = {
  plan_id: 'plan', plan_digest: 'digest', target: 'brightness@1', verdict: 'green', effects: { affected: [], issues: [], protected_change: false }, comparison: {}, cases: ['one'], users: [],
  form: { text: { name: 'Dunkelheit', help: '', diagnosis: '', unavailable: '' }, inputs: { start: { label: 'Beginn', help: 'W\u00e4hle den Anfang.' } }, outputs: {}, settings: { digits: { type: 'integer', label: 'Nachkommastellen', help: 'W\u00e4hle die Genauigkeit.', minimum: 0, maximum: 2, default: 0, unit: 'Stellen' } } },
};

type Call = { action: string; body: Record<string, unknown> };
function server(more: Record<string, unknown> = {}) {
  const calls: Call[] = [];
  vi.mocked(api).mockImplementation(async (path: string, options?: { body?: unknown }) => {
    const action = path.split('/').pop()!;
    const body = (options?.body ?? {}) as Record<string, unknown>;
    calls.push({ action, body });
    if (action === 'show') return (more.show ?? outline(body.target as keyof typeof outlines.files)) as never;
    return ({ list, preview: plan, check: plan, stage: { pending_id: 'p1' }, create: { draft_id: 'draft-1' }, ...more } as Record<string, unknown>)[action] as never;
  });
  return calls;
}

function open(path: string) {
  const router = createMemoryRouter([{ element: <EditorNavigationGuard><Outlet /></EditorNavigationGuard>, children: [
    { path: '/settings', element: <p>Einstellungsseite</p> },
    { path: '/settings/extensions', element: <ToolsPage /> },
    { path: '/settings/extensions/:kind/:fileKey/:part?', element: <ToolFilePage /> },
    { path: '/changes/waiting/:id', element: <p>Entscheidungsseite</p> },
  ] }], { initialEntries: [path] });
  render(<QueryClientProvider client={new QueryClient()}><RouterProvider router={router} /></QueryClientProvider>);
  return router;
}
const FILE = '/settings/extensions/file/brightness%401';

beforeEach(() => { vi.mocked(api).mockReset(); });

describe('tool pages', () => {
  it('separates opening, looking at the effects and deciding', async () => {
    const user = userEvent.setup();
    const calls = server();
    open('/settings/extensions');
    await user.click(await screen.findByRole('link', { name: /Dunkelheit/ }));
    await user.click(await screen.findByRole('button', { name: 'Auswirkungen zeigen' }));
    expect(await screen.findByText('0 Vertr\u00e4ge betroffen')).toBeInTheDocument();
    expect(calls.map(call => call.action)).not.toContain('stage');
    expect(calls.map(call => call.action)).not.toContain('activate');
    await user.click(screen.getByRole('button', { name: 'Zur Entscheidung' }));
    expect(await screen.findByText('Entscheidungsseite')).toBeInTheDocument();
    expect(calls.filter(call => call.action === 'stage')).toHaveLength(1);
    // Looking and staging are about the stored file; nothing was changed by you.
    expect(calls.find(call => call.action === 'stage')!.body).toEqual({ target: 'brightness@1' });
  });

  it('marks a wrong value of a new contract at its field, sends nothing and focuses it', async () => {
    const user = userEvent.setup();
    const calls = server();
    open(`${FILE}/switch`);
    await user.click(await screen.findByRole('checkbox', { name: 'Einen neuen Vertrag anlegen' }));
    await user.type(screen.getByRole('textbox', { name: /Name des neuen Vertrags/ }), 'Mein Vertrag');
    const digits = screen.getByRole('textbox', { name: /Nachkommastellen/ });
    expect(digits).toHaveValue('0');
    await user.clear(digits);
    await user.type(digits, '5');
    const before = calls.length;
    await user.click(screen.getByRole('button', { name: 'Auswahl pr\u00fcfen' }));
    expect(calls).toHaveLength(before);
    expect(screen.getAllByText(/ist zu gro\u00df/).length).toBeGreaterThan(0);
    expect(screen.getByRole('combobox', { name: /Beginn/ })).toHaveFocus();
    expect(screen.getByText('2 Angaben brauchen deine Aufmerksamkeit.')).toBeVisible();
  });

  it('previews the new contract exactly as entered', async () => {
    const user = userEvent.setup();
    const calls = server();
    open(`${FILE}/switch`);
    await user.click(await screen.findByRole('checkbox', { name: 'Einen neuen Vertrag anlegen' }));
    await user.type(screen.getByRole('textbox', { name: /Name des neuen Vertrags/ }), 'Mein Vertrag');
    await user.selectOptions(screen.getByRole('combobox', { name: /Beginn/ }), 'source-a');
    await user.click(screen.getByRole('button', { name: 'Auswahl pr\u00fcfen' }));
    await screen.findByRole('button', { name: 'Zur Entscheidung' });
    const bindings = calls.filter(call => call.action === 'preview').at(-1)!.body.bindings as Record<string, unknown>[];
    expect(bindings).toHaveLength(1);
    expect(bindings[0]).toMatchObject({ name: 'Mein Vertrag', inputs: { start: 'source-a' }, settings: { digits: 0 } });
    expect(String(bindings[0]!.contract_id)).toMatch(/^user\./);
  });

  it('asks before discarding entered values but not for an untouched mask', async () => {
    const user = userEvent.setup();
    const calls = server();
    const router = open(FILE);
    await user.click(await screen.findByRole('link', { name: 'Werkzeuge' }));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    await user.click(await screen.findByRole('link', { name: /Dunkelheit/ }));
    await user.click(await screen.findByRole('link', { name: 'Schritte und Tests \u00e4ndern' }));
    await user.type(await screen.findByRole('textbox', { name: 'Name' }), ' neu');
    // The other page of the same file keeps what you typed, without asking.
    await user.click(screen.getByRole('link', { name: 'Dunkelheit neu' }));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    await user.click(await screen.findByRole('link', { name: 'Schritte und Tests \u00e4ndern' }));
    expect(screen.getByRole('textbox', { name: 'Name' })).toHaveValue('Dunkelheit neu');
    await user.click(screen.getByRole('link', { name: 'Dunkelheit neu' }));
    await user.click(screen.getByRole('link', { name: 'Werkzeuge' }));
    const dialog = await screen.findByRole('alertdialog');
    expect(calls.map(call => call.action)).not.toContain('create');
    await user.click(within(dialog).getByRole('button', { name: 'Änderungen verwerfen' }));
    expect(router.state.location.pathname).toBe('/settings/extensions');
  });

  it('explains a step in words and keeps the formula for experts', async () => {
    server();
    open(`${FILE}/why`);
    const experts = await screen.findByRole('button', { name: 'F\u00fcr Fachleute' });
    expect(screen.getAllByText(/^Rechnet mit: /).length).toBeGreaterThan(0);
    expect(experts).toHaveAttribute('aria-expanded', 'false');
    expect(document.querySelector('code')).toBeNull();
  });

  it('saves your change as a draft only after asking', async () => {
    const user = userEvent.setup();
    // No shipped blueprint of this test has a setting, so one is added: the editor shows its start value.
    const stored = outline('brightness@1');
    const settings = { limit: { type: 'integer', label: 'Grenze', help: 'Ab hier ist es hell.', minimum: 0, maximum: 9, default: 5 } };
    const calls = server({ show: { ...stored, document: { ...stored.document, settings } } });
    open(FILE);
    const start = await screen.findByRole('textbox', { name: /Grenze/ });
    expect(start).toHaveValue('5');
    await user.clear(start);
    await user.type(start, '7');
    await user.click(screen.getByRole('button', { name: 'Entwurf speichern' }));
    expect(calls.map(call => call.action)).not.toContain('create');
    await user.click(await screen.findByRole('button', { name: 'Im Entwurf speichern' }));
    const created = calls.find(call => call.action === 'create')!;
    expect(created.body.target).toBe('brightness@1');
    expect((created.body.document as { settings: typeof settings }).settings.limit).toEqual({ ...settings.limit, default: 7 });
    expect(calls.map(call => call.action)).not.toContain('activate');
  });
});
