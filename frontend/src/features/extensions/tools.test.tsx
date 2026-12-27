import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, Outlet, RouterProvider } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { EditorNavigationGuard } from '@/features/authoring/EditorGuard';
import { api, ApiError } from '@/lib/api';
import outlines from './shipped-outlines.fixture.json';
import LimitsPage from './LimitsPage';
import ToolFilePage from './ToolFilePage';
import ToolNewPage from './ToolNewPage';
import ToolsPage from './ToolsPage';
import UsablePage from './UsablePage';

vi.mock('@/lib/api', async original => ({ ...await original<typeof import('@/lib/api')>(), api: vi.fn() }));

const outline = (name: keyof typeof outlines.files) => ({ ...outlines.files[name], schema: outlines.schemas[outlines.files[name].schema] });
const row = { id: 'brightness', version: 1, name: 'Dunkelheit', digest: 'd', target: 'brightness@1', uses: 0, description: 'Sagt, ob es dunkel ist.' };
const list = { revision: 1, versions: [row], library: { tools: [], recipes: [] }, contracts: [], sources: [{ ref: 'source-a', name: 'Quelle A' }], drafts: [], pending: [], budget: { limit: 20, used: 0, next_at: null } };
const plan = {
  plan_id: 'plan', plan_digest: 'digest', target: 'brightness@1', verdict: 'green', effects: { affected: [], issues: [], protected_change: false }, comparison: {}, cases: ['one'], users: [],
  form: { text: { name: 'Dunkelheit', help: '', diagnosis: '', unavailable: '' }, inputs: { start: { label: 'Beginn', help: 'W\u00e4hle den Anfang.' } }, outputs: {}, settings: { digits: { type: 'integer', label: 'Nachkommastellen', help: 'W\u00e4hle die Genauigkeit.', minimum: 0, maximum: 2, default: 0, unit: 'Stellen' } } },
};

const answer = (ref: string, name: string, type: string | null, value: unknown, more: object = {}) => ({ ref, kind: 'source', name, type, unit: null, value, status: 'valid', at: null, ...more });
const USABLE = { rows: [
  answer('source-a', 'Quelle A', null, 12),
  answer('source-b', 'Taster im Flur', 'text', 'kurz', { status: 'unknown', value: null }),
  answer('day.type.value', 'Kalendertag', 'enum', 'Feiertag', { kind: 'contract', contract_id: 'day.type', field: 'value', enabled: true }),
  answer('day.type.events', 'Kalendertag', 'object', { entries: 3 }, { kind: 'contract', contract_id: 'day.type', field: 'events', label: 'Termine', enabled: true }),
] };

type Call = { action: string; body: Record<string, unknown> };
function server(more: Record<string, unknown> = {}) {
  const calls: Call[] = [];
  vi.mocked(api).mockImplementation(async (path: string, options?: { body?: unknown }) => {
    const action = path.split('/').pop()!;
    const body = (options?.body ?? {}) as Record<string, unknown>;
    calls.push({ action, body });
    if (action === 'show') return (more.show ?? outline(body.target as keyof typeof outlines.files)) as never;
    return ({ list, tool_folders: { version: 0, items: [] }, usable: USABLE, preview: plan, check: plan, stage: { pending_id: 'p1' }, create: { draft_id: 'draft-1' }, ...more } as Record<string, unknown>)[action] as never;
  });
  return calls;
}

function open(path: string) {
  const router = createMemoryRouter([{ element: <EditorNavigationGuard><Outlet /></EditorNavigationGuard>, children: [
    { path: '/settings', element: <p>Einstellungsseite</p> },
    { path: '/tools', element: <ToolsPage /> },
    { path: '/tools/new', element: <ToolNewPage /> },
    { path: '/tools/usable', element: <UsablePage /> },
    { path: '/tools/limits', element: <LimitsPage /> },
    { path: '/tools/:kind/:fileKey/:part?', element: <ToolFilePage /> },
    { path: '/changes/waiting/:id', element: <p>Entscheidungsseite</p> },
  ] }], { initialEntries: [path] });
  render(<QueryClientProvider client={new QueryClient()}><RouterProvider router={router} /></QueryClientProvider>);
  return router;
}
const FILE = '/tools/file/brightness%401';
const FILE_TOOL = 'tool:titles_today@1';

beforeEach(() => { vi.mocked(api).mockReset(); });

describe('tool pages', () => {
  it('separates opening, looking at the effects and deciding', async () => {
    const user = userEvent.setup();
    const calls = server();
    open('/tools');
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
    expect(router.state.location.pathname).toBe('/tools');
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

  it('begins a file of your own under your name and leads to its text', async () => {
    const user = userEvent.setup();
    const calls = server({ show: { source: 'kind: tool', name: 'Meine Regel', edit_no: 1 } });
    const router = open('/tools');
    await user.click(await screen.findByRole('link', { name: 'Neu anlegen' }));
    await user.click(await screen.findByRole('button', { name: 'Entwurf anlegen' }));
    expect(screen.getByText('Gib deinem Werkzeug einen Namen.')).toBeVisible();
    await user.click(screen.getByRole('button', { name: /Werkzeug aus Werkzeugen/ }));
    await user.type(screen.getByRole('textbox', { name: 'Dein Name dafür' }), 'Meine Regel');
    await user.click(screen.getByRole('button', { name: 'Entwurf anlegen' }));
    expect(await screen.findByRole('textbox', { name: 'Text der Datei' })).toHaveValue('kind: tool');
    expect(calls.find(call => call.action === 'create')!.body).toEqual({ copy: 'Meine Regel', start: 'tool' });
    expect(router.state.location.pathname).toBe('/tools/draft/draft-1/text');
  });

  it('copies what exists without touching it', async () => {
    const user = userEvent.setup();
    const calls = server();
    open(FILE);
    await user.click(await screen.findByRole('link', { name: /Kopieren/ }));
    expect(await screen.findByRole('combobox', { name: 'Vorbild' })).toHaveValue('brightness@1');
    await user.type(screen.getByRole('textbox', { name: 'Dein Name dafür' }), 'Mein Zimmer');
    await user.click(screen.getByRole('button', { name: 'Entwurf anlegen' }));
    await vi.waitFor(() => expect(calls.find(call => call.action === 'create')?.body).toEqual({ copy: 'Mein Zimmer', target: 'brightness@1' }));
  });

  it('keeps an unfinished text, names the line and never loses it on a refusal', async () => {
    const user = userEvent.setup();
    const calls = server({ show: { source: 'kind: tool\nid: x', name: 'Entwurf', edit_no: 4, tools: { 'a@1': 'kind: tool' } } });
    const normal = vi.mocked(api).getMockImplementation()!;
    vi.mocked(api).mockImplementation(async (path, options) => {
      if (path.endsWith('/check')) throw new ApiError(422, 'invalid_yaml', [{ code: 'invalid_yaml', path: 'line.2', message: 'Der Text lässt sich nicht lesen.' }], '');
      return normal(path, options) as never;
    });
    open('/tools/draft/draft-1/text');
    const area = await screen.findByRole<HTMLTextAreaElement>('textbox', { name: 'Text der Datei' });
    await user.type(area, 'y');
    await user.click(screen.getByRole('button', { name: 'Prüfen' }));
    expect(await screen.findByText('Stelle: Zeile 2')).toBeVisible();
    expect([area.value.slice(area.selectionStart, area.selectionEnd), area.value]).toEqual(['id: xy', 'kind: tool\nid: xy']);
    await user.click(screen.getByRole('button', { name: 'Entwurf speichern' }));
    await vi.waitFor(() => expect(calls.find(call => call.action === 'edit')?.body).toEqual({ draft_id: 'draft-1', edit_no: 4, source: 'kind: tool\nid: xy', tools: { 'a@1': 'kind: tool' }, renumber: true }));
  });

  it('tries a rule on real values and past days and changes nothing', async () => {
    const user = userEvent.setup();
    const stored = outline('brightness@1');
    const inputs = { press: { type: 'event', label: 'Taster', help: 'Ein Taster.', required: true, quality: 'valid' }, extra: { type: 'text', label: 'Zusatz', help: 'Ein Wort.', required: false, quality: 'valid' } };
    const document = { ...stored.document, inputs, settings: {}, outputs: { result: { type: 'instant', label: 'Bis', help: 'Ende.' } }, text: { ...(stored.document as { text: object }).text, name: 'Probe', diagnosis: 'Gilt bis {result}.' } };
    const row = (at: string, status: string, outputs = {}) => ({ at, status, reason: status === 'valid' ? null : 'input_unavailable', outputs });
    const calls = server({ show: { ...stored, document }, trial: {
      now: { ...row('2032-04-05T10:00:00Z', 'valid', { result: '2032-04-05T16:00:00Z' }), inputs: { press: { ref: 'source-b', value: null, status: 'unknown', reason: null } }, steps: { inner: 7 }, next_due: null },
      past: { since: '2032-04-04T10:00:00Z', until: '2032-04-05T10:00:00Z', stopped: false, shortened: false, without_history: ['source-b'], steps: 3, changes: [row('2032-04-04T10:00:00Z', 'unknown'), row('2032-04-04T12:00:00Z', 'valid', { result: '2032-04-05T16:00:00Z' })] },
    } });
    open(`${FILE}/real`);
    await user.click(await screen.findByRole('button', { name: 'Ausprobieren' }));
    // Nothing is sent before the needed source is chosen; the optional one may stay open.
    expect(calls.map(call => call.action)).not.toContain('trial');
    const words = screen.getByRole('combobox', { name: /Zusatz/ });
    expect(within(words).getAllByRole('option').map(option => option.textContent)).toEqual(['Keine Angabe', 'Quelle A', 'Taster im Flur', 'Kalendertag · Antwort']);
    await user.selectOptions(screen.getByRole('combobox', { name: /^Taster/ }), 'source-b');
    await user.click(screen.getByRole('button', { name: 'Auch gestern' }));
    await user.click(screen.getByRole('button', { name: 'Ausprobieren' }));
    expect(await screen.findByRole('heading', { name: /^Gilt bis .*18:00 Uhr\.$/ })).toBeVisible();
    expect(screen.getByText('Ohne gespeicherten Verlauf: Taster im Flur.')).toBeVisible();
    expect(screen.getByText(/^2 Antworten seit /)).toBeVisible();
    expect(document.outputs).toBeDefined();
    expect(window.document.body.textContent).not.toMatch(/T16:00|input_unavailable|undefined|\[object/);
    expect(calls.find(call => call.action === 'trial')!.body).toEqual({ target: 'brightness@1', inputs: { press: 'source-b' }, settings: {}, days: 1 });
    expect(calls.map(call => call.action).filter(action => ['stage', 'create', 'activate', 'preview'].includes(action))).toEqual([]);
  });

  it('lists everything a rule can read with its value and finds it by name', async () => {
    const user = userEvent.setup();
    server();
    open('/tools/usable');
    expect(await screen.findByRole('link', { name: /Quelle A/ })).toHaveTextContent('Art noch offen12');
    expect(screen.getByRole('link', { name: /Taster im Flur/ })).toHaveTextContent('Unbekannt');
    expect(screen.getByRole('link', { name: /Kalendertag · Termine/ })).toHaveTextContent('3 Einträge');
    await user.type(screen.getByRole('searchbox'), 'kalender');
    expect(screen.queryByText('Quelle A')).not.toBeInTheDocument();
  });

  it('says honestly what still needs a new version', async () => {
    server();
    open('/tools/limits');
    for (const part of ['Neue Verbindungswege', 'Neue Arten von Seiten', 'Neue Python-Bibliotheken', 'Korrekturen an der Sicherheit']) expect(await screen.findByText(part)).toBeVisible();
  });

  it('adds a tool as a step of another tool, with everything it needs', async () => {
    const user = userEvent.setup();
    const composite = outline('tool:titles_today@1');
    const calls = server();
    const normal = vi.mocked(api).getMockImplementation()!;
    vi.mocked(api).mockImplementation(async (path, options) => {
      const target = (options?.body as { target?: string } | undefined)?.target;
      if (path.endsWith('/show')) return (target === FILE_TOOL ? composite : outline(target as keyof typeof outlines.files)) as never;
      if (path.endsWith('/list')) return { ...list, library: { tools: [{ target: 'tool:weekday@1', name: 'Wochentag', version: 1 }], recipes: [] } } as never;
      return normal(path, options) as never;
    });
    open(`/tools/file/${encodeURIComponent(FILE_TOOL)}`);
    await user.type(await screen.findByRole('textbox', { name: /^Name für „Schritte/ }), 'Nummer');
    await user.selectOptions(screen.getByRole('combobox', { name: 'Womit rechnet dieser Schritt?' }), 'weekday@1');
    await user.click(screen.getByRole('button', { name: 'Schritte: Eintrag ergänzen' }));
    expect(await screen.findByRole('combobox', { name: /^Datum/ })).toBeVisible();
    expect(calls.map(call => call.action)).not.toContain('create');
  });
});
