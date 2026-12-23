import type { Page } from '@playwright/test';
import { household, type Scenario } from '../household';
import type { View } from './view';

type Json = Record<string, unknown>;
const WAIT = 'presence.mika.location';

/** The household with one waiting time, so two states differ in something a person can read. */
function state(grace: number, change?: (config: ReturnType<typeof household>) => void) {
  const config = household();
  config.contracts.find(row => row.contract_id === WAIT)!.parameters = { grace_s: grace };
  change?.(config);
  return config;
}
const without = (config: ReturnType<typeof household>, id: string) => { config.contracts = config.contracts.filter(row => row.contract_id !== id); };
const REVISIONS = [
  { revision: 12, checksum: 'example', created_at: '2027-12-20T18:00:00+01:00', config: state(120) },
  { revision: 11, checksum: 'example', created_at: '2027-12-18T17:00:00+01:00', config: state(90, config => without(config, 'climate.bath.temperature')) },
  { revision: 10, checksum: 'example', created_at: '2027-12-12T09:30:00+01:00', config: state(60, config => { without(config, 'climate.bath.temperature'); config.contracts.find(row => row.contract_id === 'opening.door')!.display_name = 'Tür im Flur'; }) },
];
const summary = (draft_id: string, display_name: string, base_revision: number, more: Json = {}) => ({ draft_id, display_name, draft_version: 1, base_revision, base_status: 'known', lifecycle: 'open', created_at: '2027-12-20T19:00:00+01:00', updated_at: '2027-12-20T19:30:00+01:00', ...more });
const OPEN = [summary('d-wait', 'Längere Wartezeit', 12), summary('d-windows', 'Neue Fenster', 11)];
const DONE = [summary('d-done', 'Temperatur im Bad ergänzt', 11, { lifecycle: 'completed', completed_revision: 12 })];

const LIBRARY = { versions: [
  { id: 'tool.round', version: 1, name: 'Auf halbe Grad runden', kind: 'tool' }, { id: 'tool.round', version: 2, name: 'Auf halbe Grad runden', kind: 'tool' },
  { id: 'bp.motion', version: 1, name: 'Licht bei Bewegung', kind: 'blueprint' }, { id: 'bp.motion', version: 2, name: 'Licht bei Bewegung', kind: 'blueprint' }, { id: 'bp.motion', version: 3, name: 'Licht bei Bewegung', kind: 'blueprint' },
], contracts: [] };

/** A server with drafts and stored states; saving keeps what was sent, as the real one does. */
function changes(): Scenario {
  let draft = state(300);
  let version = 1;
  return {
    config: config => { draft = state(300); version = 1; config.contracts.find(row => row.contract_id === WAIT)!.parameters = { grace_s: 120 }; },
    api: (name, body, url) => {
      if (name === 'registry/revisions') return REVISIONS;
      if (name === 'registry/active') return REVISIONS[0];
      if (name === 'registry/drafts') return url.searchParams.get('lifecycle') === 'completed' ? DONE : OPEN;
      if (name === 'registry/drafts/d-wait') {
        if (body?.config) { draft = body.config as typeof draft; version += 1; }
        return { ...OPEN[0], draft_version: version, config: draft };
      }
      if (name === 'registry/drafts/d-wait/validate' || name === 'registry/validate') return { valid: true, issues: [] };
      if (name === 'registry/drafts/d-wait/activation-preview') return { activation_effects_version: 1, effects_digest: 'effects', comparison_digest: 'comparison', expected_active_revision: 12, context_effects: [{ contract_id: WAIT, storage: 'timer', slot: 'grace', case: 'restart', reason: 'parameters_changed' }], retention: { shortening: [] }, required_confirmations: [], no_effect: false };
      if (name === 'registry/drafts/d-wait/continuations') return { session_id: 'session', session_version: 1, status: 'open', decisions: {}, config: draft, conflicts: [{ path: `/contracts/${WAIT}/parameters/grace_s`, kind: 'value', base: 90, draft: 300, current: 120, digests: ['a', 'b', 'c'] }] };
      if (name === 'management/extensions/v1/list') return LIBRARY;
      if (name === 'management/extensions/v1/uses') return { contracts: ['tool:tool.round@2', 'bp.motion@3'].includes(String(body?.target)) ? ['opening.flat'] : [] };
      return undefined;
    },
  };
}

const click = (name: string) => (page: Page) => page.getByRole('button', { name, exact: true }).first().click();
/** Typed but not yet saved: today only the expert view of a draft allows that. */
const unsaved = async (page: Page) => {
  await page.getByRole('button', { name: 'Technische Details' }).last().click();
  const field = page.getByLabel('Konfiguration-JSON');
  await field.fill((await field.inputValue()).replace('"grace_s": 300', '"grace_s": 600'));
  await click('Text in den Entwurf übernehmen')(page);
  await page.evaluate(() => { window.location.hash = '#/changes/drafts/d-wait'; });
  await page.getByRole('heading', { name: 'Längere Wartezeit' }).waitFor();
};
const steps = (...actions: ((page: Page) => Promise<unknown>)[]) => async (page: Page) => { for (const action of actions) await action(page); };

const view = (key: string, path: string, sees: string | RegExp, more: Partial<View> = {}): View => ({ key, path, sees, scenario: changes(), ...more });

export const changeViews: View[] = [
  view('entwuerfe', '/changes/drafts', 'Längere Wartezeit', { light: true }),
  view('entwurf', '/changes/drafts/d-wait', 'Entwurf prüfen'),
  view('kopie', '/changes/drafts/d-wait', 'Entwurf anlegen', { act: click('Kopie anlegen') }),
  view('verlassen', '/changes/drafts/d-wait/all', 'Du hast noch Eingaben', { act: steps(unsaved, click('Schließen')) }),
  view('entwurfdiff', '/changes/drafts/d-wait/all', 'Im Entwurf speichern?', { act: steps(unsaved, click('Entwurf prüfen')) }),
  view('gespeichert', '/changes/drafts/d-wait/all', 'Dein Entwurf ist gespeichert', { act: steps(unsaved, click('Entwurf prüfen'), click('Im Entwurf speichern')) }),
  view('uebernahme', '/changes/drafts/d-wait', 'Entwurf übernehmen?', { act: steps(click('Entwurf prüfen'), page => page.locator('button:enabled', { hasText: 'Jetzt übernehmen' }).waitFor()) }),
  view('konflikt', '/changes/drafts/d-wait/conflict', 'Damals'),
  view('aufraeumen', '/changes/drafts', 'Alte Entwürfe löschen?', { act: click('Aufräumen') }),
  view('versionen', '/changes/versions', 'Erster Stand', { light: true }),
  view('vergleich', '/changes/versions/compare?a=11&b=12', 'Was ist anders?'),
  view('stand-werkzeug', '/changes/versions/tool/tool.round', 'ausgewählt'),
  view('stand-bauplan', '/changes/versions/blueprint/bp.motion?fassung=2', 'ausgewählt'),
  view('stand-vertrag', `/changes/versions/contract/${WAIT}?fassung=2`, 'Zu dieser Version wechseln'),
  view('rueckweg', `/changes/versions/contract/${WAIT}/switch?fassung=2`, 'Die Prüfung ist bestanden.'),
];
