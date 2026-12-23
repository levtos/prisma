import type { Page } from '@playwright/test';
import type { Scenario } from '../household';
import type { View } from './view';

/** Package 6 (#309), decisions and AI activations: an invented waiting list and history. */
type Json = Record<string, unknown>;
const form = (name: string) => ({ text: { name, help: 'Sagt, ob ein Fenster offen ist.', diagnosis: 'Fenster offen: {open}.', unavailable: 'Ich weiß es gerade nicht.' }, inputs: {}, outputs: {}, settings: {} });
const answer = (open: boolean) => ({ status: 'valid', open });
const effects = (more: Json = {}) => ({ affected: ['opening.flat'], selected: ['opening.flat'], issues: [], protected_change: false, protection: [], readers: {}, ...more });
const card = (pending_id: string, more: Json = {}) => ({
  pending_id, display_revision: 1, origin: 'mcp', locked: false, at: '2027-12-21T08:20:00+01:00', reason: 'Die Wartezeit war zu kurz.', retry_at: null, failure: null, changes: null,
  target: 'open_windows@3', verdict: 'green', effects: effects(), names: { 'opening.flat': 'Fenster' }, cases: [], form: form('Offene Fenster'),
  comparison: { 'opening.flat': { before: answer(false), after: answer(false), history: { complete: true, compared: 8, changed: 0 } } }, ...more,
});
const FAILED = card('p-failed', { reason: '', verdict: 'failed', failure: { code: 'example_mismatch', message: 'Ein Beispiel in der Datei stimmt nicht – korrigiere es.' }, effects: effects({ affected: [], selected: [] }), comparison: {}, names: {} });
const GAP = card('p-gap', { verdict: 'incomplete', effects: effects({ issues: [{ contract: 'opening.flat', code: 'history_context_missing' }] }), comparison: { 'opening.flat': { before: answer(false), after: answer(true), history: { complete: false, compared: 8, changed: 1 } } } });
const GUARD = card('p-guard', { effects: effects({ protected_change: true, protection: [{ code: 'marked', contract: 'opening.flat' }] }) });
const LIMIT = card('p-limit', { retry_at: '2027-12-21T09:05:00+01:00' });
const access = [
  { name: 'cli', mode: 'prepare', issued: true, issued_at: '2027-12-01T10:00:00+01:00', overlap_until: null },
  { name: 'mcp', mode: 'switch', issued: true, issued_at: '2027-12-01T10:00:00+01:00', overlap_until: null },
];
const overview = (pending: Json[], budget: Json) => ({ revision: 12, versions: [{ id: 'open_windows', version: 2, name: 'Offene Fenster', digest: 'x', target: null, uses: 1 }], library: { tools: [], recipes: [] }, contracts: [], sources: [], drafts: [], pending, budget, access, marks: [] });
const switched = (request_id: string, at: string, more: Json) => ({ request_id, at, ai: true, by: 'mcp', prepared_by: 'mcp', reason: '', revision: 12, target: 'open_windows@2', name: 'Offene Fenster', version: 2, undo: 'possible', contracts: [], ...more });
const ACTIVITY = {
  items: [
    switched('r-1', '2027-12-21T08:05:00+01:00', { reason: 'Die Wartezeit war zu kurz.', contracts: [{ id: 'opening.flat', name: 'Fenster', before: 1, after: 2, difference: { values: [{ label: 'Wartezeit', unit: 'min', before: 10, after: 15 }], parts: [] } }] }),
    switched('r-2', '2027-12-20T17:00:00+01:00', { name: 'Heizen', version: 3, undo: 'newer', contracts: [{ id: 'climate.bath.temperature', name: 'Heizung und Erinnerung', before: 2, after: 3, difference: { values: [], parts: ['compute'] } }] }),
    switched('r-3', '2027-12-19T12:00:00+01:00', { ai: false, by: 'ingress', prepared_by: 'ingress' }),
  ],
  next_offset: null, budget: { limit: 20, used: 1, next_at: null },
};

function server(pending: Json[], budget: Json = { limit: 20, used: 1, next_at: null }): Scenario {
  return {
    api: (name, body) => {
      if (name === 'management/extensions/v1/list') return body?.only === 'pending' ? { revision: 12, waiting: pending.length } : overview(pending, budget);
      if (name === 'management/extensions/v1/activity') return ACTIVITY;
      return undefined;
    },
  };
}
const all = server([FAILED, GAP, GUARD, LIMIT], { limit: 20, used: 20, next_at: '2027-12-21T09:05:00+01:00' });
const view = (key: string, path: string, sees: string | RegExp, more: Partial<View> = {}): View => ({ key, path, sees, scenario: all, ...more });
const click = (name: string) => (page: Page) => page.getByRole('button', { name, exact: true }).first().click();

export const decideViews: View[] = [
  view('wartet', '/changes/waiting', 'Ein Teil ist noch unklar', { light: true }),
  view('fehlgeschlagen', '/changes/waiting/p-failed', 'Solange die Datei nicht stimmt'),
  view('luecke', '/changes/waiting/p-gap', 'Für den Vergleich fehlen'),
  view('schutz', '/changes/waiting/p-guard', 'Darum entscheidest du selbst.'),
  view('limit', '/changes/waiting/p-limit', 'Die KI darf erst ab'),
  view('freie-ki', '/changes/drafts', 'Die KI darf selbst wechseln', { scenario: server([card('p-free')]) }),
  view('ki', '/changes/ai', 'Eine Änderung in der letzten Stunde', { light: true }),
  view('ki-detail', '/changes/ai/r-1', '10 → 15 Minuten'),
  view('wartet-folgen', '/changes/waiting/p-gap/effects', 'Bisheriger Verlauf'),
  view('wartet-ablehnen', '/changes/waiting/p-guard', 'Vorschlag ablehnen?', { act: click('Ablehnen') }),
  view('ki-vergleich', '/changes/ai/r-2/compare', 'Der Rechenweg ist anders.'),
  view('wartet-uebersicht', '/', /^KI-Verbindung . /, { scenario: server([card('p-free')]) }),
];
