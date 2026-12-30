import { readFileSync } from 'node:fs';
import type { Page } from '@playwright/test';
import { contract, type Scenario } from '../household';
import type { View } from './view';

/** What a person sets themselves since 2.0.0b2 (#346, package 3): rooms, values, colours and pictures. */
type Json = Record<string, unknown>;
export const BRIGHTNESS = 'light.outdoor';
const LEVELS = { spring_dark: 300, spring_bright: 500, summer_dark: 400, summer_bright: 600, autumn_dark: 300, autumn_bright: 500, winter_dark: 200, winter_bright: 400 };
export const brightness: Scenario = {
  config: config => {
    const templates = JSON.parse(readFileSync('../examples/time-templates-v1.json', 'utf8')) as unknown; const found: Json[] = [];
    const visit = (value: unknown) => { if (Array.isArray(value)) value.forEach(visit); else if (value && typeof value === 'object') { const row = value as Json; if (row.type_id === 'outdoor.brightness' && row.schema) found.push(row); else Object.values(row).forEach(visit); } };
    visit(templates); (config.definitions as Json[]).push(found[0]!);
    config.contracts.push(contract(BRIGHTNESS, 'Helligkeit draußen', 'outdoor.brightness', 1, [], { parameters: LEVELS }));
  },
};
const shades = (background: string, surface: string, text: string, accent: string, rest: [string, string, string]) => ({ background, surface, text, accent, good: rest[0], warn: rest[1], bad: rest[2] });
export const FOREST = { id: 'forest', name: 'Wald', light: shades('#eef5ee', '#ffffff', '#16241a', '#1f6b3a', ['#13704f', '#925000', '#b52c38']), dark: shades('#0e1a12', '#16261b', '#eef5ee', '#8fe0a8', ['#5ee1ba', '#ffcc77', '#ff9eab']) };
/** The household keeps the colour worlds; what is written comes back. */
export function worlds(...items: unknown[]): Scenario {
  let stored = { kind: 'colour_worlds', version: 1, items };
  return { api: (name, body) => { if (name !== 'household/lists/colour_worlds') return undefined; if (body) stored = { kind: 'colour_worlds', version: stored.version + 1, items: body.items as unknown[] }; return stored; } };
}
const fill = (label: string, value: string) => (page: Page) => page.getByRole('textbox', { name: label, exact: true }).fill(value);
const mark = async (page: Page) => { for (const name of ['Kontakt im Bad', 'Fühler im Bad']) await page.getByRole('checkbox', { name }).click(); await page.getByRole('combobox', { name: 'Bereich' }).selectOption({ label: 'Eigenen Bereichsnamen eingeben' }); };

export const ownViews: View[] = [
  { key: 'bereiche-quellen', path: '/sources/rooms', sees: 'Kontakt im Bad', light: true },
  { key: 'bereiche-mehrere', path: '/sources/rooms', sees: 'Name des Bereichs', act: async page => { await mark(page); await page.getByRole('textbox', { name: 'Name des Bereichs' }).fill('System'); } },
  { key: 'bereiche-vertraege', path: '/contracts/rooms', sees: 'Heizung' },
  { key: 'werte', path: `/contracts/view/${BRIGHTNESS}/limits`, sees: 'Dunkel unter 300 lx, hell ab 500 lx.', scenario: brightness, light: true },
  { key: 'werte-falsch', path: `/contracts/view/${BRIGHTNESS}/limits`, sees: 'Dunkel unter 400 lx, hell ab 600 lx.', scenario: brightness, act: page => page.getByRole('spinbutton').first().fill('900') },
  { key: 'farbwelten', path: '/settings/appearance', sees: 'Eigene Farbwelten', scenario: worlds(FOREST), light: true },
  { key: 'farbwelt', path: '/settings/appearance/colours/forest', sees: 'Farbwelt ändern', scenario: worlds(FOREST), light: true },
  { key: 'farbwelt-unlesbar', path: '/settings/appearance/colours/forest', sees: /schlecht zu lesen/, scenario: worlds(FOREST), act: fill('Schrift', '#777777') },
];
