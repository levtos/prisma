import type { Page } from '@playwright/test';
import type { Scenario } from '../household';
import type { View } from './view';

/** Package 6 (#309), accesses: both fixed keys with invented rights. No key value is ever shown. */
const access = [
  { name: 'cli', mode: 'read', issued: true, issued_at: null, overlap_until: null },
  { name: 'mcp', mode: 'switch', issued: true, issued_at: null, overlap_until: null },
];
const list = {
  revision: 12, versions: [], library: { tools: [], recipes: [] }, contracts: [], sources: [], drafts: [], pending: [],
  budget: { limit: 20, used: 3, next_at: null }, access, marks: [],
};
const scenario: Scenario = {
  api: (name, body) => {
    if (name === 'management/extensions/v1/list') return body?.only === 'pending' ? { revision: 12, waiting: 0 } : list;
    if (name === 'management/extensions/v1/access') return { name: body?.name, mode: body?.mode, token: body?.rotate ? 'beispiel-ohne-wert' : null, overlap_until: null };
    return undefined;
  },
};
const view = (key: string, path: string, sees: string | RegExp, more: Partial<View> = {}): View => ({ key, path, sees, scenario, ...more });
const press = (...names: string[]) => async (page: Page) => {
  for (const name of names) await page.getByRole('button', { name, exact: true }).last().click();
};
const KEY = '/settings/keys/mcp';

export const accessViews: View[] = [
  view('zugaenge', '/settings/keys', 'Wer hat Zugriff?', { light: true }),
  view('zugang', KEY, 'Dieser Schlüssel gehört zur KI.'),
  view('notbremse', KEY, /Die Sperre stoppt jeden weiteren Zugriff/, { act: press('Notbremse') }),
  view('bereit', KEY, /Auch offene Aufträge warten auf dich/, { act: press('Notbremse', 'Nur bereitstellen') }),
  view('gesperrt-ki', KEY, 'Die KI kann diesen Schlüssel nicht mehr verwenden.', { act: press('Notbremse', 'Sofort sperren') }),
  view('erneuern', KEY, /Der bisherige Schlüssel verliert seinen Zugriff/, { act: page => page.getByRole('button', { name: /Schlüssel erneuern/ }).click() }),
  view('einmal', KEY, 'Du kannst ihn nur einmal übernehmen.', { act: async page => { await page.getByRole('button', { name: /Schlüssel erneuern/ }).click(); await press('Jetzt erneuern')(page); } }),
  view('grenze', '/settings/keys/limit', 'Nur du darfst diese Zahl ändern.', { light: true }),
];
