import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { beforeEach, expect, it, vi } from 'vitest';
import { initAppearance } from '@/lib/appearance';
import { SHIPPED } from '@/lib/colours';
import { installFakeApi, reply } from '../../../test/fakeApi';
import AppearancePage from './AppearancePage';
import ColourPage from './ColourPage';

vi.mock('@/features/dayphase/useDay', () => ({ useToday: () => ({}) }));
const forest = { id: 'forest', name: 'Wald', ...SHIPPED.graphit };
function open(path: string, items: unknown[]) {
  const fake = installFakeApi(); let stored = { kind: 'colour_worlds', version: items.length, items };
  fake.routes.push({ match: /^household\/lists\/colour_worlds$/, method: 'GET', respond: () => reply(200, stored) }, { match: /^household\/lists\/colour_worlds$/, method: 'PUT', respond: (_path, body) => { const sent = body as { expected_version: number; items: unknown[] }; stored = { kind: 'colour_worlds', version: sent.expected_version + 1, items: sent.items }; return reply(200, stored); } });
  const router = createMemoryRouter([{ path: '/settings/appearance', element: <AppearancePage /> }, { path: '/settings/appearance/colours/:id', element: <ColourPage /> }], { initialEntries: [path] });
  render(<QueryClientProvider client={new QueryClient()}><RouterProvider router={router} /></QueryClientProvider>);
  return () => stored.items as typeof forest[];
}
beforeEach(() => { localStorage.clear(); initAppearance(); });

it('makes, names and uses an own colour world, with a preview at once (#346)', async () => {
  const user = userEvent.setup(); const stored = open('/settings/appearance', []);
  await user.click(await screen.findByRole('link', { name: /Neue Farbwelt/ }));
  const name = await screen.findByRole('textbox', { name: 'Name' }); await user.clear(name); await user.type(name, 'Abendrot');
  fireEvent.change(screen.getByLabelText('Hintergrund auswählen'), { target: { value: '#fff4ee' } });
  expect(screen.getByTestId('preview-light')).toHaveStyle({ '--color-canvas': '#fff4ee' });
  await user.click(screen.getByRole('button', { name: 'Dunkel' })); expect(screen.getByLabelText('Hintergrund auswählen')).toHaveValue('#111419');
  await user.click(screen.getByRole('button', { name: 'Speichern' }));
  await waitFor(() => expect(stored()).toHaveLength(1)); expect(stored()[0]).toMatchObject({ name: 'Abendrot', light: { background: '#fff4ee' }, dark: { background: '#111419' } });
  expect(await screen.findByRole('combobox', { name: 'Farben' })).toHaveDisplayValue('Abendrot'); expect(document.documentElement.style.getPropertyValue('--background')).toBe('#fff4ee');
});

it('explains an unreadable choice, offers the way out and never locks you out', async () => {
  const user = userEvent.setup(); const stored = open('/settings/appearance/colours/forest', [forest]);
  const text = await screen.findByRole('textbox', { name: 'Schrift' }); await user.clear(text); await user.type(text, 'eeeeee');
  expect(screen.getByText(/„Schrift“ ist auf „Hintergrund“ schlecht zu lesen\. Der Kontrast ist 1,1, .* Nimm eine dunklere Farbe\./)).toBeVisible();
  expect(screen.getByRole('button', { name: 'Speichern' })).toBeDisabled();
  await user.click(screen.getByRole('button', { name: 'Lesbar machen' })); expect(screen.queryByText(/schlecht zu lesen/)).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Speichern' })); await waitFor(() => expect(stored()[0]!.light.text).not.toBe('#191a22'));
});

it('copies and deletes', async () => {
  const user = userEvent.setup(); const stored = open('/settings/appearance/colours/forest', [forest]);
  await user.click(await screen.findByRole('button', { name: 'Kopieren' })); expect(await screen.findByDisplayValue('Wald (Kopie)')).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Speichern' })); await waitFor(() => expect(stored().map(item => item.name)).toEqual(['Wald', 'Wald (Kopie)']));
  expect(new Set(stored().map(item => item.id)).size).toBe(2);
  await user.click(await screen.findByRole('link', { name: 'Wald' })); await user.click(await screen.findByRole('button', { name: 'Löschen' }));
  await user.click(screen.getAllByRole('button', { name: 'Löschen' }).at(-1)!); await waitFor(() => expect(stored().map(item => item.name)).toEqual(['Wald (Kopie)']));
});
