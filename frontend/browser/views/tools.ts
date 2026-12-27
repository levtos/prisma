import type { Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { Scenario } from '../household';
import type { View } from './view';

/** Package 6 (#309), tool pages: an invented day-part blueprint in the shape the server answers. */
type Json = Record<string, unknown>;
const outlines = JSON.parse(readFileSync(resolve('src/features/extensions/shipped-outlines.fixture.json'), 'utf-8')) as { schemas: Json[]; files: Record<string, { document: Json; schema: number }> };
const shipped = (name: string) => ({ document: outlines.files[name]!.document, schema: outlines.schemas[outlines.files[name]!.schema]!, python: false });
const schema = shipped('brightness@1').schema;

const DOCUMENT: Json = {
  ...shipped('brightness@1').document, id: 'day_part', version: 3,
  text: { name: 'Tagesphase', description: 'Sagt, welcher Abschnitt des Tages gerade ist.', help: 'Wähle, wann die Nacht beginnt.', diagnosis: 'Gerade ist {part}.', unavailable: 'Ohne Uhrzeit gibt es keine Antwort.' },
  inputs: { hour: { type: 'integer', label: 'Stunde', help: 'Wie spät ist es?', minimum: 0, maximum: 23, required: true, quality: 'valid' } },
  settings: { night: { type: 'integer', label: 'Nacht beginnt um', help: 'Ab dieser Stunde ist Nacht.', unit: 'Uhr', minimum: 0, maximum: 23, default: 22 } },
  outputs: { part: { type: 'text', label: 'Abschnitt', help: 'Tag oder Nacht.' } },
  compute: { missing: { status: 'unknown', reason: 'input_unavailable' }, guards: [], steps: { part: { expr: '"Nacht" if hour >= night else "Tag"' } }, return: ['part'] },
  tests: { cases: [{ case: 'evening', input: { hour: 23 }, expect: { status: 'valid', part: 'Nacht' }, now: '2027-12-21T22:00:00Z' }] },
};
const FORM = { text: DOCUMENT.text, inputs: DOCUMENT.inputs, outputs: DOCUMENT.outputs, settings: DOCUMENT.settings };
const row = (id: string, version: number, name: string, description: string, uses: number) => ({ id, version, name, digest: 'x', target: `${id}@${version}`, uses, description, example: null });
const list = {
  revision: 12,
  versions: [row('day_part', 3, 'Tagesphase', 'Sagt, welcher Abschnitt des Tages gerade ist.', 1), row('day_part', 2, 'Tagesphase', 'Sagt, welcher Abschnitt des Tages gerade ist.', 0), row('windows', 1, 'Alle Fenster zu', 'Sagt, ob alle Fenster zu sind.', 2)],
  library: {
    tools: [{ target: 'tool:all_closed@1', name: 'Teile zählen', category: 'calculation', description: 'Zählt, wie viele Teile zu sind.', uses: 2 }, { target: 'tool:dew_point@1', name: 'Taupunkt', category: 'formula', description: 'Rechnet aus Wärme und Feuchte.', uses: 0 }],
    recipes: [{ name: 'Tagesphase ausprobieren', target: 'brightness@1', description: 'Ein fertiges Beispiel zum Ansehen.', example: 'Dunkel: Ja.' }],
  },
  contracts: [{ id: 'day.part', name: 'Tagesphase', version: 2, target: 'day_part@2', tools: [] }, { id: 'day.part.flat', name: 'Abendlicht', version: 3, target: 'day_part@3', tools: [] }],
  sources: [{ ref: 'clock', name: 'Uhr im Flur' }], drafts: [], pending: [], budget: { limit: 20, used: 1, next_at: null }, access: [], marks: [],
};
const plan = (more: Json = {}) => ({
  plan_id: 'plan', plan_digest: 'digest', target: 'day_part@3', verdict: 'green', cases: ['evening'], form: FORM, names: {}, users: [], comparison: {},
  effects: { affected: [], selected: [], issues: [], protected_change: false, protection: [], readers: {} }, ...more,
});
const USED = plan({
  names: { 'day.part': 'Tagesphase', 'day.part.flat': 'Abendlicht' },
  users: [{ contract_id: 'day.part', inputs: { hour: 'clock' }, settings: {} }, { contract_id: 'day.part.flat', inputs: { hour: 'clock' }, settings: {} }],
});
const CHAIN = plan({
  verdict: 'incomplete', names: { window: 'Fenster', heating: 'Heizung', reminder: 'Erinnerung' },
  effects: { affected: ['window', 'heating', 'reminder'], selected: ['window'], issues: [{ contract: 'heating', code: 'history_context_missing' }], protected_change: false, protection: [], readers: {} },
});

const usable = (ref: string, name: string, type: string | null, value: unknown, more: Json = {}) => ({ ref, kind: 'source', name, type, unit: null, value, status: 'valid', at: null, ...more });
const answers = (id: string, name: string, fields: [string, string, unknown][]) => fields.map(([field, type, value]) => usable(`${id}.${field}`, name, type, value, { kind: 'contract', contract_id: id, field, enabled: true }));
const USABLE = [
  usable('clock', 'Uhr im Flur', 'number', 23, { unit: 'Uhr' }), usable('button', 'Taster am Bett', 'text', 'kurz'), usable('bins', 'Müllkalender', 'object', { entries: 12 }), usable('group', 'Lampen im Wohnzimmer', 'bool', true), usable('attic', 'Fühler unter dem Dach', 'number', null, { status: 'unknown' }),
  ...answers('day.part', 'Tagesphase', [['value', 'enum', 'Nacht'], ['end', 'timestamp', '2027-12-21T06:12:00Z'], ['date', 'text', 'Dienstag']]),
  ...answers('people', 'Wer ist zu Hause', [['value', 'bool', true]]),
];
const tried = { at: '2027-12-21T07:23:00Z', status: 'valid', reason: null, outputs: { part: 'Nacht' } };
const TRIAL = {
  now: { ...tried, inputs: { hour: { ref: 'clock', value: 23, status: 'valid', reason: null } }, steps: { part: 'Nacht' }, trace: {}, next_due: '2027-12-21T22:00:00Z' },
  past: { since: '2027-12-18T07:23:00Z', until: '2027-12-21T07:23:00Z', stopped: false, shortened: false, without_history: [], steps: 40, changes: [18, 19, 20].flatMap(day => [{ ...tried, at: `2027-12-${day}T21:00:00Z` }, { ...tried, at: `2027-12-${day + 1}T05:00:00Z`, outputs: { part: 'Tag' } }]).concat({ ...tried, at: '2027-12-21T07:01:00Z', status: 'unknown', outputs: {} as never, reason: 'input_unavailable' as never }) },
};
const TEXT = `# Ein Bauplan ist eine Regel. Zeilen mit # sind nur Erklärung.\nkind: contract_blueprint\nid: day_part\nversion: 3\ninterface: 1\norigin: local\ntext:\n  name: "Tagesphase"\n  description: "Sagt, welcher Abschnitt des Tages gerade ist."\ninputs:\n  hour: {type: integer, minimum: 0, maximum: 23, required: true, quality: valid, label: "Stunde", help: "Wie spät ist es?"}\ncompute:\n  steps:\n    part: {expr: 'select(hour >= night, "Nacht", "Tag")'}\n`;

function server(preview: Json = plan()): Scenario {
  return {
    api: (name, body) => {
      if (name === 'management/extensions/v1/list') return body?.only === 'pending' ? { revision: 12, waiting: 0 } : list;
      if (name === 'management/extensions/v1/activity') return { items: [{ request_id: 'mine', at: '2027-12-21T07:05:00Z', ai: false, by: 'human', prepared_by: 'human', reason: '', name: 'Tagesphase', version: 3, contracts: [{ id: 'day.part', name: 'Tagesphase im Haus', before: 2, after: 3, difference: { values: [{ label: 'Nacht beginnt um', unit: 'Uhr', before: 21, after: 22 }], parts: [] } }], undo: 'possible' }], next_offset: null, budget: { used: 0, limit: 20, next_at: null } };
      if (name === 'management/extensions/v1/usable') return { rows: USABLE };
      if (name === 'management/extensions/v1/trial') return body?.days ? TRIAL : { ...TRIAL, past: null };
      if (name === 'management/extensions/v1/show' && !body?.outline) return { source: TEXT, tools: {}, name: 'Tagesphase' };
      if (name === 'management/extensions/v1/show') return body?.target === 'tool:all_closed@1' ? shipped('tool:all_closed@1') : { document: DOCUMENT, schema, python: false };
      if (name === 'management/extensions/v1/preview') return preview;
      if (name === 'management/extensions/v1/check') return plan();
      if (name === 'management/extensions/v1/simulate') return plan({ simulation: { status: 'valid', part: 'Nacht', next_due: '2027-12-22T06:00:00+01:00' } });
      return undefined;
    },
  };
}
/** The same file with a pace of its own (#332). */
export const paceScenario: Scenario = { api: (name, body, url) => name === 'management/extensions/v1/show' ? { document: { ...DOCUMENT, schedule: { min_interval_s: 60, max_wait_s: 900 } }, schema, python: false } : server().api?.(name, body, url) };
const FILE = '/tools/file/day_part%403';
const view = (key: string, path: string, sees: string | RegExp, more: Partial<View> = {}): View => ({ key, path, sees, scenario: server(), ...more });
const click = (name: string) => (page: Page) => page.getByRole('button', { name, exact: true }).first().click();

const tryReal = (days: string) => async (page: Page) => { await page.getByRole('combobox', { name: /^Stunde/ }).selectOption('clock'); await page.getByRole('button', { name: days }).click(); await page.getByRole('button', { name: 'Ausprobieren', exact: true }).click(); };
const TOOLS = plan({ names: { 'day.part': 'Tagesphase' }, effects: { affected: ['day.part'], selected: ['day.part'], issues: [], protected_change: false, protection: [], readers: {}, tools: [{ target: 'tool:pickaxe@1', name: 'Spitzhacke', issue: null }, { target: 'tool:pocket_knife@1', name: 'Taschenmesser', issue: 'port_mismatch' }] } });

export const toolViews: View[] = [
  view('werkneu', '/tools/new', 'Womit fängst du an?', { light: true }),
  view('werkkopie', '/tools/new?from=brightness%401', 'Vorbild'),
  view('werktext', `${FILE}/text`, 'Als Text bearbeiten', { light: true }),
  view('texthilfe', `${FILE}/text`, 'Rundet auf so viele Stellen.', { act: click('Was kann ich in einer Rechnung benutzen?') }),
  view('echt', `${FILE}/real`, 'Jetzt käme heraus', { act: tryReal('Nur jetzt'), light: true }),
  view('echttage', `${FILE}/real`, 'So wäre es gewesen', { act: tryReal('Letzte 3 Tage') }),
  view('benutzbar', '/tools/usable', 'Antworten deiner Verträge', { light: true }),
  view('wechsel', '/tools/changes', '„Tagesphase“ · Fassung 3'),
  view('zurueck', '/tools/changes/mine', 'Prisma stellt den Stand davor wieder her.', { act: click('Zurücknehmen') }),
  view('updates', '/tools/limits', 'Das braucht eine neue Version', { light: true }),
  view('kettenteile', `${FILE}/effects`, 'Passt noch nicht zur neuen Fassung und bleibt bei der bisherigen.', { scenario: server(TOOLS) }),
  view('werkzeuge', '/tools', 'Mitgelieferte Ordner', { light: true }),
  view('werkdatei', '/tools', 'Neue Art · noch nicht aktiv', { act: page => page.locator('input[type=file]').setInputFiles({ name: 'tagesphase.yaml', mimeType: 'text/yaml', buffer: Buffer.from('kind: contract_blueprint') }) }),
  view('editor', FILE, 'Was soll passieren?', { light: true }),
  view('bauentwurf', FILE, 'Bleibt erst im Entwurf.', { act: click('Entwurf speichern') }),
  view('schritte', `${FILE}/steps`, 'Jeder Schritt hat eine Aufgabe.'),
  view('maske', `${FILE}/try`, /Nächster Wechsel/, { act: click('Tagesphase ausprobieren'), light: true }),
  view('felder', `${FILE}/more`, 'Jede Frage bekommt ein passendes Feld.'),
  view('werkgrund', `${FILE}/why`, 'So funktioniert deine Probe.'),
  view('folgen', `${FILE}/effects`, '0 Verträge betroffen', { light: true }),
  view('umstellen', `${FILE}/switch`, 'Tagesphase · bisher Fassung 2', { scenario: server(USED) }),
  view('ketten', `${FILE}/chain`, 'Diese Verträge hängen mit daran.', { scenario: server(CHAIN) }),
];
