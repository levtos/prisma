import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { identityEffects } from './identity';
import { IdentityDialog } from './IdentityDialog';
import { installFakeApi, sampleConfig } from '../../../test/fakeApi';

const config = sampleConfig({
  sources: [{ source_id: 'source_a', display_name: 'Quelle A', dependency_id: 'dep' }],
  bindings: [{ binding_id: 'bind_a', source_id: 'source_a' }],
  contracts: [
    { contract_id: 'room.one', display_name: 'Raum eins', type_id: 'x', type_version: 1, inputs: [{ name: 'in', ref: 'source_a' }] },
    { contract_id: 'room.two', display_name: 'Raum zwei', type_id: 'x', type_version: 1, inputs: [{ name: 'in', ref: 'room.one.value' }] },
    { contract_id: 'room.free', display_name: 'Raum frei', type_id: 'x', type_version: 1, inputs: [] },
  ],
});

it('lists what follows from a new Kennung and detects collisions without touching the registry', () => {
  const before = structuredClone(config);
  expect(identityEffects(config, 'contracts', 'contract_id', 'room.one', 'room.new')).toEqual({ problem: undefined, users: ['Raum zwei'], keepsProjection: true });
  expect(identityEffects(config, 'sources', 'source_id', 'source_a', 'quelle_b')).toMatchObject({ users: ['Raum eins', 'bind_a'], keepsProjection: false });
  expect(identityEffects(config, 'contracts', 'contract_id', 'room.free', 'room.new').users).toEqual([]);
  expect(identityEffects(config, 'contracts', 'contract_id', 'room.one', '').problem).toBe('empty');
  expect(identityEffects(config, 'contracts', 'contract_id', 'room.one', ' room.one ').problem).toBe('same');
  expect(identityEffects(config, 'contracts', 'contract_id', 'room.one', '1 bad').problem).toBe('invalid');
  expect(identityEffects(config, 'contracts', 'contract_id', 'room.one', 'ROOM.TWO').problem).toBe('taken');
  expect(identityEffects(config, 'contracts', 'contract_id', 'room.one', 'source_a').problem).toBe('taken');
  expect(config).toEqual(before);
});

it('explains the follow-up list at the field and allows abort without a write', async () => {
  const fake = installFakeApi({ revisions: [{ revision: 1, checksum: 'synthetic', config, created_at: '2032-04-05T12:00:00Z' }] });
  const user = userEvent.setup();
  let closed = 0;
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><IdentityDialog open onClose={() => { closed += 1; }} collection="contracts" idKey="contract_id" id="room.one" /></QueryClientProvider>);
  const dialog = await screen.findByRole('dialog', { name: 'Kennung ändern' });
  const field = within(dialog).getByRole('textbox', { name: /^Neue Kennung/ });
  await user.type(field, 'room.two');
  expect(await within(dialog).findByText('Diese Kennung ist schon vergeben – wähle eine andere.')).toBeVisible();
  expect(field).toHaveAttribute('aria-invalid', 'true');
  await user.clear(field); await user.type(field, 'room.new');
  expect(await within(dialog).findByText(/Raum zwei/)).toBeVisible();
  expect(within(dialog).getByText(/Home-Assistant-Entität bleibt unter der alten Kennung/)).toBeVisible();
  expect(within(dialog).getByText('Im Änderungsprotokoll steht: room.one → room.new.')).toBeVisible();
  await user.click(within(dialog).getByRole('button', { name: 'Abbrechen' }));
  expect(closed).toBe(1);
  expect(fake.calls.filter(call => call.method !== 'GET')).toEqual([]);
});

it('saves only after the server preview and shows the saved identifier when reopened', async () => {
  const fake = installFakeApi({ revisions: [{ revision: 1, checksum: 'synthetic', config, created_at: '2032-04-05T12:00:00Z' }] });
  let identifier = 'room.one';
  fake.routes.push(
    { match: /\/identity$/, method: 'GET', respond: () => Response.json({ identifier }) },
    { match: /\/identity\/preview$/, method: 'POST', respond: (_path, body) => Response.json({ preview_id: 'preview', old: identifier, new: body.identifier, users: ['Raum zwei'], keeps_projection: true }) },
    { match: /\/identity\/save$/, method: 'POST', respond: (_path, body) => {
      expect(body.preview_id).toBe('preview');
      expect(body.request_id).toMatch(/^[a-f0-9-]{36}$/);
      identifier = 'room.new';
      return Response.json({ identifier });
    } },
  );
  const user = userEvent.setup();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const element = (open: boolean) => <QueryClientProvider client={client}><IdentityDialog open={open} onClose={() => view.rerender(element(false))} collection="contracts" idKey="contract_id" id="room.one" /></QueryClientProvider>;
  const view = render(element(true));
  const dialog = await screen.findByRole('dialog', { name: 'Kennung ändern' });
  await user.type(within(dialog).getByRole('textbox', { name: /^Neue Kennung/ }), 'room.new');
  await user.click(within(dialog).getByRole('button', { name: 'Folgen prüfen' }));
  const confirm = await within(dialog).findByRole('button', { name: 'Kennung ändern' });
  expect(identifier).toBe('room.one');
  await user.click(confirm);
  await waitFor(() => expect(dialog).not.toBeVisible());
  view.rerender(element(true));
  expect(identifier).toBe('room.new');
  await user.type(screen.getByRole('textbox', { name: /^Neue Kennung/ }), 'room.next');
  expect(await screen.findByText('Im Änderungsprotokoll steht: room.new → room.next.')).toBeVisible();
});
