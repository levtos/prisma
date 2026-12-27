import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it } from 'vitest';
import { Workbench } from '@/Workbench';
import { PageLoading } from '@/components/PageLoading';
import { t } from '@/i18n';
import type { JsonObject } from '@/lib/json';
import example from '../test/fixtures/example-registry.json';
import { reply, installFakeApi, makeDraft } from '../test/fakeApi';
import { idleLive } from '../test/harness';

beforeEach(() => { sessionStorage.clear(); localStorage.clear(); });
afterEach(cleanup);
const config = example as unknown as JsonObject;
const routes = [
  // #323: the expert tools open a plain page; diagram, lists and editors moved one level down (checked below).
  ['/contracts/relations/all', 'alpha9.pages.graph'],
  ['/templates/all', 'alpha9.pages.templatesOwn'], ['/templates/built-in', 'alpha9.pages.templatesBuiltin'],
  [`/templates/details/${example.definitions[0]!.type_id}/1/all`, 'alpha9.pages.template'],
  ['/templates/details/missing/1', 'alpha9.pages.template'],
  // #323: the former source page lives at /sources/technical; the new overview is checked below.
  ...['technical', 'bindings', 'dependencies'].map(section => [`/sources/${section}`, `alpha9.pages.${section === 'technical' ? 'sources' : section}`]),
  // #323: the former catalog collection lives at /sources/catalogs/all; the new catalog page is checked below.
  ['/sources/catalogs/all', 'alpha9.pages.catalogs'],
  // #323: the full lists and the full editor moved to /changes/…/all; the new pages are checked below.
  ['/changes/all/drafts', 'alpha9.pages.drafts'], ['/changes/drafts/d1/all', 'alpha9.pages.draft'], ['/changes/drafts/missing/all', 'alpha9.pages.draft'],
  // #323: the file pages ask a question now; they are checked below (also under their former addresses).
  ['/changes/all/versions', 'alpha9.pages.versions'], ['/catalog-care/all', 'b17.catalogDescription'],
  // #323: the technical views moved to /settings/…/all; the pages in everyday words are checked below.
  ['/settings/system/all', 'alpha9.system.description'],
  ['/settings/installation/all', 'alpha9.pages.installation'], ['/settings/connections/all', 'alpha9.pages.connections'],
  // #309: the role keys moved to /settings/keys/all; /settings/keys is the page of the two AI accesses.
  ['/settings/keys/all', 'alpha9.pages.keys'], ['/settings/log/all', 'alpha9.pages.log'], ['/settings/diagnostics/all', 'alpha9.pages.diagnostics'],
  ['/settings/operations/all', 'b26.operations.description'], ['/settings/diagnostics/system-state', 'b26.system.description'],
];
function app(path: string) {
  const api = installFakeApi({ revisions: [{ revision: 1, checksum: 'a'.repeat(64), created_at: '2026-10-18T10:00:00Z', config }], drafts: [makeDraft('d1', config)] });
  // #323: the plain operations page shows its action only next to real values.
  api.routes.push({ match: /^operations\/settings$/, respond: () => reply(200, { notice: null, settings: [{ key: 'load_interactive_wait_s', name: 'Wartezeit', explanation: 'Beispielwert', value: 2, default: 2, active_value: 2, minimum: 1, maximum: 10, integer: true, unit: 's', restart_required: true, pending_restart: false }] }) });
  if (path === '/sources/catalogs') {
    api.routes.push({ match: /^catalogs$/, respond: () => reply(200, []) });
    api.routes.push({ match: /^catalogs\/care/, respond: () => reply(200, { items: [], next_cursor: null }) });
  }
  window.location.hash = `#${path}`;
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Workbench onSetup={() => {}} live={idleLive()} /></QueryClientProvider>);
  return api;
}
it.each(routes)('%s has a title, an everyday explanation and one primary page action', async (path, key) => {
  const api = app(path!);
  await screen.findByText(t(key!), {}, { timeout: 8000 });
  await waitFor(() => expect(document.querySelector('[data-page-loading]')).toBeNull());
  const description = screen.getByText(t(key!));
  expect(description).toBeVisible();
  expect(description.textContent).toMatch(/^Hier kannst du /);
  const header = description.closest('[data-page-header]')!;
  expect(within(header as HTMLElement).getByRole('heading', { level: 1 }).textContent?.trim()).not.toBe('');
  const actions = path === '/settings/operations/all' ? screen.getByRole('button', { name: t('b26.operations.save') }).closest('footer') : header;
  expect(actions).toBeInTheDocument();
  const primary = within(actions as HTMLElement).getAllByRole('button').filter(button => button.dataset.variant === 'primary');
  expect(primary).toHaveLength(1);
  expect(api.calls.filter(call => call.method !== 'GET')).toEqual([]);
}, 15_000);

// #322: contract pages ask and answer a question instead of explaining themselves.
it.each([
  ['/changes/drafts', 'Was möchtest du ändern?', 'Ein Entwurf gilt erst, wenn du ihn übernimmst.', ['Neuer Entwurf']],
  ['/changes/versions', 'Was möchtest du ändern?', 'Ein Entwurf gilt erst, wenn du ihn übernimmst.', ['Vergleichen']],
  ['/import-export', 'Was möchtest du ändern?', 'Ein Entwurf gilt erst, wenn du ihn übernimmst.', ['Sicherung prüfen']],
  ['/changes/transfer', 'Was möchtest du ändern?', 'Ein Entwurf gilt erst, wenn du ihn übernimmst.', ['Sicherung prüfen']],
  ['/import-export/read', 'Datei einlesen', 'Erst wird geprüft, dann geändert.', ['Prüfen']],
  ['/contracts/import/json', 'Datei einlesen', 'Erst wird geprüft, dann geändert.', ['Prüfen']],
  ['/jobs', 'Was möchtest du ändern?', 'Ein Entwurf gilt erst, wenn du ihn übernimmst.', []],
  ['/contracts/list/all', 'Was möchtest du wissen?', 'Jeder Vertrag beantwortet eine Frage über dein Zuhause.', ['Neuer Vertrag']],
  [`/contracts/view/${example.contracts[0]!.contract_id}`, example.contracts[0]!.contract_id, 'Zustand', []],
  ['/contracts/view/missing', 'Verträge', 'Diesen Vertrag gibt es nicht mehr', ['Alle zeigen']],
  ['/sources/devices', 'Woher kommen die Antworten?', 'Eine Quelle liefert eine Angabe für deine Verträge.', ['Hinzufügen']],
  ['/sources/freshness', 'Woher kommen die Antworten?', 'Eine Quelle liefert eine Angabe für deine Verträge.', ['Hinzufügen']],
  ['/sources/catalogs', 'Mediathek', 'Finde Titel und lege fest, was beim Abspielen passiert.', ['Apps und Geräte']],
  ['/settings', 'Was möchtest du einstellen?', 'Hier siehst du auch, ob Prisma Hilfe braucht.', ['Wie geht es Prisma?']],
  ['/settings/system', 'Wie geht es Prisma?', 'Offene Aufgaben', []],
  ['/settings/installation', 'Prisma einrichten', 'Deine Angaben bleiben erhalten.', ['Weiter zur Ablage']],
  ['/settings/connections', 'Verbindungen', 'Wann kam die letzte Antwort?', []],
  ['/settings/notifications', 'Wann soll ich Bescheid sagen?', 'Fehlende Antworten und fehlende Einstellungen sind zwei verschiedene Dinge.', ['Prüfen']],
  ['/settings/retention', 'Wie lange bleiben deine Werte?', 'Ältere Messungen lassen sich später nicht zurückholen.', ['Prüfen']],
  ['/settings/appearance', 'Aussehen', 'Du kannst die Farben jederzeit wieder ändern.', ['Fertig']],
  ['/settings/expert', 'Expertenbereich', 'Wobei brauchst du Hilfe?', []],
  ['/contracts/relations/graph', 'Was gehört zusammen?', 'Folge der Antwort von der Meldung bis zum letzten Vertrag.', []],
  ['/templates/own', 'Vorlagen', 'Eine Vorlage erklärt, wie eine Antwort entsteht.', []],
  [`/templates/details/${example.definitions[0]!.type_id}/1`, example.definitions[0]!.type_id, 'Eigene Vorlage · Fassung 1', ['Regel bearbeiten']],
  ['/catalog-care', 'Katalogpflege', 'Die Prüfung löscht nichts.', []], // no catalog in the fixture
  ['/catalog-care/title-sync', 'Einträge übertragen', 'Du siehst immer zuerst, was sich ändert.', ['Auswahl prüfen']],
  ['/settings/log', 'Protokoll', 'Wer hat was geändert?', []],
  ['/settings/diagnostics', 'Fehlersuche', 'Warum fehlt die Antwort?', ['Nachweis ansehen']],
  ['/settings/diagnostics/evidence', 'Was war damals bekannt?', 'Was war damals bekannt?', []],
  ['/settings/diagnostics/storage', 'Speicherplatz', 'Prisma räumt nur auf, wenn du es startest.', []],
  ['/settings/diagnostics/restart', 'Wie viel Zeit bleibt?', 'Laufende Zeiten, auch nach einem Neustart.', []],
  ['/settings/operations', 'Betrieb', 'Manche Werte gelten erst nach einem Neustart.', ['Prüfen']],
])('%s has a title, a plain sentence and at most one primary action', async (path, title, sentence, primary) => {
  const api = app(path);
  expect(await screen.findByText(sentence, {}, { timeout: 8000 })).toBeVisible();
  await waitFor(() => expect(document.querySelector('[data-page-loading]')).toBeNull());
  expect(screen.getAllByRole('heading', { level: 1 }).map(heading => heading.textContent)).toEqual([title]);
  // The same action may appear twice in the markup: beside the title and, on a phone, below the search.
  const actions = () => [...new Set([...screen.getByRole('main').querySelectorAll('[data-variant="primary"]')].map(action => action.textContent?.trim()))];
  await waitFor(() => expect(actions()).toEqual(primary)); // #323: some pages load their values after the title
  // #323: the appearance preview shows today's answer; `day-phase/plan` only calculates and writes nothing.
  // #309: the drafts page asks what waits for you; the extension `list` action is a read sent as POST.
  expect(api.calls.filter(call => call.method !== 'GET' && !['day-phase/plan', 'management/extensions/v1/list'].includes(call.path))).toEqual([]);
}, 15_000);

it('retains the page rule while loading, without offering a premature action', () => {
  render(<PageLoading />);
  expect(screen.getByRole('heading', { level: 1, name: 'Prisma' })).toBeVisible();
  expect(screen.getByRole('button', { name: 'Seite neu laden' })).toBeDisabled();
  expect(screen.getByText(t('alpha9.pages.app'))).toBeVisible();
});

it('the connection action performs a read only check and never configures Home Assistant', async () => {
  const api = app('/settings/connections/all'); // #323: the check button lives on the technical view
  const button = await screen.findByRole('button', { name: t('alpha9.actions.checkConnections') });
  await userEvent.click(button);
  await waitFor(() => expect(api.calls.some(call => call.path === 'ha/entities?limit=1')).toBe(true));
  expect(api.calls.filter(call => call.method !== 'GET')).toEqual([]);
});
