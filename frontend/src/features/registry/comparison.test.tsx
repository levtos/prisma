import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { expect, it } from 'vitest';
import type { JsonObject } from '@/lib/json';
import { Comparison } from './Comparison';
import { differences } from './differences';

const state = (contracts: JsonObject[]): JsonObject => ({ contracts, sources: [], bindings: [], dependencies: [] });
const row = (id: string, extra: JsonObject = {}): JsonObject => ({ contract_id: id, display_name: `Vertrag ${id}`, enabled: true, parameters: {}, ...extra });

it('says "Alles bleibt wie bisher" for two identical states', () => {
  render(<MemoryRouter><Comparison before={state([row('a')])} after={state([row('a')])} /></MemoryRouter>);
  expect(screen.getByText('Alles bleibt wie bisher')).toBeVisible();
  expect(screen.queryByRole('list')).not.toBeInTheDocument();
});

it('names what was added, removed and changed and keeps the technical paths folded away', async () => {
  const before = state([row('a'), row('b'), row('c')]);
  const after = state([row('a', { display_name: 'Neuer Name', enabled: false, parameters: { x: 1 } }), row('b'), row('d')]);
  expect(differences(before, after).map(entry => [entry.id, entry.change])).toEqual([['a', 'changed'], ['d', 'added'], ['c', 'removed']]);
  render(<MemoryRouter><Comparison before={before} after={after} /></MemoryRouter>);
  expect(screen.getByText('Vertrag Neuer Name: geändert')).toBeVisible();
  expect(screen.getByText('Name: Vertrag a → Neuer Name')).toBeVisible();
  expect(screen.getByText('Zustand: aktiv → aus')).toBeVisible();
  expect(screen.getByText('1 weitere Angaben geändert')).toBeVisible();
  expect(screen.getByText('Vertrag Vertrag d: neu')).toBeVisible();
  expect(screen.getByText('Vertrag Vertrag c: entfernt')).toBeVisible();
  const items = screen.getAllByRole('listitem');
  expect(within(items[0]!).getByRole('link', { name: 'Vertrag öffnen' })).toHaveAttribute('href', '/contracts/view/a');
  expect(within(items[2]!).queryByRole('link')).not.toBeInTheDocument();
  expect(screen.queryByText('/contracts/0/enabled')).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Technische Einzelheiten' }));
  expect(screen.getByText('/contracts/0/enabled')).toBeVisible();
});

it('warns when the target holds no contract any more', () => {
  render(<MemoryRouter><Comparison before={state([row('a')])} after={state([])} /></MemoryRouter>);
  expect(screen.getByText(/enthält keinen Vertrag mehr/)).toBeVisible();
});
