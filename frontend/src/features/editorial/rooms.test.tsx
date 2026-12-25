import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeEach, expect, it, vi } from 'vitest';
import type { HaEntity } from '@/lib/types';
import { installFakeApi, reply } from '../../../test/fakeApi';
import { NO_ROOM, sourceRoom, type EditorialRow, type Room } from './model';
import RoomsPage from './RoomsPage';

const seen = vi.hoisted(() => ({ rows: [] as unknown[] }));
const entity = (entity_id: string, area_id: string | null, area_name: string | null) => ({ entity_id, area_id, area_name }) as HaEntity;
const entities = [entity('sensor.one', 'bath', 'Bad'), entity('sensor.two', 'hall', 'Flur'), entity('sensor.three', null, null)];
vi.mock('@/features/sources/useHaCatalog', () => ({ useHaCatalog: () => ({ entities, areas: [{ area_id: 'bath', area_name: 'Bad' }, { area_id: 'hall', area_name: 'Flur' }], isError: false }) }));
vi.mock('@/features/authoring/WorkingDocument', () => ({ useWorkingDocument: () => ({ editing: false }) }));
vi.mock('@/features/sources/pages/useSources', () => ({ useSources: () => ({ loading: false, now: 0, config: { contracts: [] }, items: [['one', 'Fühler', 'sensor.one'], ['two', 'Taster', 'sensor.two'], ['three', 'Speicher', 'sensor.three']].map(([id, name, entityId]) => ({ id, name, entityId })) }) }));

const stored = (id: string, room: Room, editorial_version = 1): EditorialRow => ({ object: { kind: 'source', id }, editorial_version, category: 'other', room });
const own = (name: string): Room => ({ ...NO_ROOM, mode: 'manual', name });
beforeEach(() => { seen.rows = [stored('two', own('Technik'))]; });
function open(path = '/sources/rooms') {
  const fake = installFakeApi(); let body: unknown;
  fake.routes.push({ match: /^editorial$/, respond: () => reply(200, { items: seen.rows, draft_items: [] }) }, { match: /^editorial\/rooms$/, method: 'PUT', respond: (_path, sent) => { body = sent; return reply(200, { items: [] }); } });
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter initialEntries={[path]}><RoomsPage kind="source" /></MemoryRouter></QueryClientProvider>);
  return () => body;
}

it('gives several sources one own area without a room, in one step (#346)', async () => {
  const user = userEvent.setup(); const sent = open();
  // What Home Assistant says stands there until somebody chooses.
  expect(await screen.findByRole('heading', { name: 'Bad' })).toBeVisible(); expect(screen.getByRole('heading', { name: 'Technik' })).toBeVisible(); expect(screen.getByRole('heading', { name: 'Kein Bereich' })).toBeVisible();
  await user.click(screen.getByRole('checkbox', { name: 'Taster' })); await user.click(screen.getByRole('checkbox', { name: 'Speicher' }));
  const select = screen.getByRole('combobox', { name: 'Bereich' }); expect([...(select as HTMLSelectElement).options].map(option => option.text)).toContain('Technik');
  await user.selectOptions(select, 'Eigenen Bereichsnamen eingeben'); await user.type(screen.getByRole('textbox', { name: /Name des Bereichs/ }), 'System');
  await user.click(screen.getByRole('button', { name: '2 Änderungen prüfen' })); expect(await screen.findByRole('dialog')).toHaveTextContent('Taster, Speicher');
  await user.click(screen.getByRole('button', { name: 'Jetzt speichern' }));
  await waitFor(() => expect(sent()).toMatchObject({ items: [{ object: { kind: 'source', id: 'two' }, expected_editorial_version: 1, room: { mode: 'manual', name: 'System' } }, { object: { kind: 'source', id: 'three' }, expected_editorial_version: 0, room: { name: 'System' } }] }));
});

it('goes back to the room of Home Assistant and leaves alone what has none', async () => {
  const user = userEvent.setup(); const sent = open();
  await user.click(await screen.findByRole('checkbox', { name: 'Taster' })); await user.click(screen.getByRole('checkbox', { name: 'Speicher' }));
  await user.selectOptions(screen.getByRole('combobox', { name: 'Bereich' }), 'Wie in Home Assistant'); expect(screen.getByText(/Eine markierte hat in Home Assistant keinen Bereich/)).toBeVisible();
  await user.click(screen.getByRole('button', { name: '2 Änderungen prüfen' })); await user.click(await screen.findByRole('button', { name: 'Jetzt speichern' }));
  await waitFor(() => expect((sent() as { items: unknown[] }).items).toEqual([{ object: { kind: 'source', id: 'two' }, expected_editorial_version: 1, room: { mode: 'suggested', area_id: 'hall', name: 'Flur', icon: 'mdi:home', missing: false } }]));
});

it('follows Home Assistant until somebody chooses, and keeps the choice then', () => {
  expect(sourceRoom(undefined, entities[0]).name).toBe('Bad'); expect(sourceRoom(stored('one', NO_ROOM, 0), entities[0]).name).toBe('Bad');
  expect(sourceRoom(stored('one', NO_ROOM), entities[0]).mode).toBe('none'); expect(sourceRoom(stored('one', own('System')), entities[0]).name).toBe('System');
  expect(sourceRoom(stored('one', { ...own('Alt'), mode: 'suggested', area_id: 'bath' }), entities[0]).name).toBe('Bad');
});
