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

function server(preview: Json = plan()): Scenario {
  return {
    api: (name, body) => {
      if (name === 'management/extensions/v1/list') return body?.only === 'pending' ? { revision: 12, waiting: 0 } : list;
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
const FILE = '/settings/extensions/file/day_part%403';
const view = (key: string, path: string, sees: string | RegExp, more: Partial<View> = {}): View => ({ key, path, sees, scenario: server(), ...more });
const click = (name: string) => (page: Page) => page.getByRole('button', { name, exact: true }).first().click();

export const toolViews: View[] = [
  view('werkzeuge', '/settings/extensions', 'Baupläne', { light: true }),
  view('werkdatei', '/settings/extensions', 'Neue Art · noch nicht aktiv', { act: page => page.locator('input[type=file]').setInputFiles({ name: 'tagesphase.yaml', mimeType: 'text/yaml', buffer: Buffer.from('kind: contract_blueprint') }) }),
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
