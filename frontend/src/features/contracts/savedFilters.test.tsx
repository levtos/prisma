import { useState } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { installFakeApi, reply } from '../../../test/fakeApi';
import { ArrangeFilters, choiceOf, KeepFilter, type SavedFilter, useSavedFilters } from './savedFilters';

function Page({ choice }: { choice: Record<string, string> }) {
  const { items } = useSavedFilters(); const [open, setOpen] = useState(false);
  return <><ul>{items.map(item => <li key={item.id}>{item.name}</li>)}</ul><KeepFilter choice={choiceOf(choice)} onSaved={() => undefined} /><button onClick={() => setOpen(true)}>Bearbeiten</button>{open && <ArrangeFilters onClose={() => setOpen(false)} />}</>;
}

const names = () => screen.getAllByRole('listitem', { hidden: true }).map(item => item.textContent);

/** A server that keeps one list and refuses a write on top of an old version. */
function household(items: SavedFilter[] = []) {
  let stored = { version: items.length, items };
  const fake = installFakeApi(); const written: unknown[] = [];
  fake.routes.push({ match: /^household\/lists\/contract_filters/, respond: (_path, body) => {
    if (!body) return reply(200, stored);
    const next = body as { expected_version: number; items: SavedFilter[] };
    if (next.expected_version !== stored.version) return reply(409, { error: 'household_list_conflict' });
    written.push(next); stored = { version: stored.version + 1, items: next.items }; return reply(200, stored);
  } });
  return { written, client: new QueryClient({ defaultOptions: { queries: { retry: false } } }), now: () => stored, set: (next: typeof stored) => { stored = next; } };
}

it('keeps a choice under your name, renames, moves and deletes it', async () => {
  const { client, written, now } = household(); const user = userEvent.setup();
  const show = (choice: Record<string, string>) => <QueryClientProvider client={client}><Page choice={choice} /></QueryClientProvider>;
  const view = render(show({ room: 'ha:bath', health: 'all', q: '' }));
  await user.type(await screen.findByRole('textbox', { name: 'Diese Auswahl behalten als' }), ' Bad ');
  await user.click(screen.getByRole('button', { name: 'Filter speichern' }));
  expect(await screen.findByText('Diese Auswahl hast du als „Bad“ gespeichert.')).toBeVisible();
  expect(now().items).toMatchObject([{ name: 'Bad', filter: { room: 'ha:bath' } }]); expect(Object.keys(now().items[0]!.filter)).toEqual(['room']);

  view.rerender(show({ category: 'sleep_wake' }));
  const field = await screen.findByRole('textbox', { name: 'Diese Auswahl behalten als' });
  await user.type(field, 'bad'); expect(screen.getByText('So heißt schon ein anderer Filter.')).toBeVisible(); expect(screen.getByRole('button', { name: 'Filter speichern' })).toBeDisabled();
  await user.clear(field); await user.type(field, 'Nachts'); await user.click(screen.getByRole('button', { name: 'Filter speichern' }));
  await waitFor(() => expect(names()).toEqual(['Bad', 'Nachts']));

  await user.click(screen.getByRole('button', { name: 'Bearbeiten' }));
  await user.click(screen.getByRole('button', { name: 'Nachts nach oben' }));
  const first = screen.getByRole('textbox', { name: 'Filter 1' }); await user.clear(first); await user.type(first, 'Nacht');
  await user.click(screen.getByRole('button', { name: 'Bad löschen' })); expect(names()).toEqual(['Bad', 'Nachts']);
  await user.click(screen.getByRole('button', { name: 'Speichern' }));
  await waitFor(() => expect(names()).toEqual(['Nacht'])); expect(written).toHaveLength(3);
});

it('shows the other device\'s list instead of overwriting it', async () => {
  const page = household([{ id: 'n', name: 'Nacht', filter: { category: 'sleep_wake' } }]); const user = userEvent.setup();
  render(<QueryClientProvider client={page.client}><Page choice={{}} /></QueryClientProvider>); await waitFor(() => expect(names()).toEqual(['Nacht']));
  page.set({ version: 9, items: [{ id: 'x', name: 'Vom Handy', filter: { q: 'licht' } }] });
  await user.click(screen.getByRole('button', { name: 'Bearbeiten' })); await user.click(screen.getByRole('button', { name: 'Nacht löschen' })); await user.click(screen.getByRole('button', { name: 'Speichern' }));
  expect(await screen.findByText(/Ein anderes Gerät hat diese Liste gerade geändert/)).toBeVisible(); expect(page.now().items[0]!.name).toBe('Vom Handy');
  await waitFor(() => expect(names()).toEqual(['Vom Handy'])); await user.click(screen.getByRole('button', { name: 'Neuen Stand zeigen' }));
  expect(screen.getByRole('textbox', { name: 'Filter 1' })).toHaveValue('Vom Handy');
});
