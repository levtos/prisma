import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { beforeEach, expect, it } from 'vitest';
import { useState } from 'react';
import { installFakeApi, sampleConfig } from '../../../test/fakeApi';
import type { Registry } from '@/lib/types';
import { DraftEditor } from './DraftEditor';
import { EditorNavigationGuard } from './EditorGuard';
import { WorkingDocumentProvider } from './WorkingDocument';
import { plannedObject } from './objectSave';
import { asArray } from './model';

beforeEach(() => sessionStorage.clear());

const contract = { contract_id: 'synthetic.contract', display_name: 'Synthetic name', type_id: 'test.type', type_version: 1, enabled: true, inputs: [], parameters: {} };
const base = sampleConfig({ contracts: [contract] }) as unknown as Registry;
const revision = { revision: 1, config: base as never, checksum: 'sum', created_at: '2026-01-01T00:00:00Z' };

function Subject({ onSaved }: { onSaved: (config: Registry) => void }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState(contract.display_name);
  const next = () => ({ ...base, contracts: [{ ...contract, display_name: name }] }) as Registry;
  return <>
    <button onClick={() => setOpen(true)}>Open editor</button>
    {open && <DraftEditor title="Synthetic editor" objectTarget={{ kind: 'contract', id: 'synthetic.contract' }} base={base} input={name} dirty={name !== contract.display_name} plan={() => ({ config: next() })} onClose={() => setOpen(false)} onSaved={saved => onSaved(saved.config)}>
      <label>Name<input value={name} onChange={event => setName(event.target.value)} /></label>
    </DraftEditor>}
  </>;
}

function mount(onSaved: (config: Registry) => void) {
  const router = createMemoryRouter([{ path: '/', element: <EditorNavigationGuard><Subject onSaved={onSaved} /></EditorNavigationGuard> }]);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <WorkingDocumentProvider validateDebounceMs={100_000}><RouterProvider router={router} /></WorkingDocumentProvider>
  </QueryClientProvider>);
}

it('plans exactly one changed object and leaves several or other changes to the multi-change path', () => {
  const renamed = { ...base, contracts: [{ ...contract, display_name: 'Synthetic other' }] } as Registry;
  expect(plannedObject(base, renamed)).toEqual({ kind: 'contract', id: 'synthetic.contract', payload: asArray(renamed.contracts)[0] });
  const removed = { ...base, contracts: [] } as Registry;
  expect(plannedObject(base, removed)).toEqual({ kind: 'contract', id: 'synthetic.contract', payload: null });
  const two = { ...renamed, contracts: [...asArray(renamed.contracts), { ...contract, contract_id: 'synthetic.second' }] } as Registry;
  expect(plannedObject(base, two)).toBeNull();
  expect(plannedObject(base, { ...renamed, notifications: { enabled: true } } as unknown as Registry)).toBeNull();
});

it('saves one object on row storage after its preview, without a draft', async () => {
  const api = installFakeApi({ revisions: [revision] });
  api.routes.push(
    { match: /^info$/, respond: () => new Response(JSON.stringify({ version: 'b38', api_protocol: 1, object_storage: true, bridge_protocol: 1, config_schema_version: 1, installation_id: 'inst-1', installation_label: 'Test', epoch_id: 'e1', publication_seq: 1, server_time: '2026-01-01T00:00:00Z' }), { status: 200 }) },
    { match: /^registry\/objects\/contract\/synthetic\.contract$/, method: 'GET', respond: () => new Response(JSON.stringify({ payload: contract, row_version: 3 }), { status: 200 }) },
    { match: /\/preview$/, method: 'POST', respond: () => new Response(JSON.stringify({ preview_id: 'preview-1', object_id: 'synthetic.contract', operation: 'update', row_version: 3, changed_fields: ['display_name'], field_changes: [{ field: 'display_name', before: 'Synthetic', after: 'Synthetic renamed' }], affected_contracts: ['synthetic.reader'], affected_count: 1, findings: [] }), { status: 200 }) },
    { match: /\/save$/, method: 'POST', respond: () => new Response(JSON.stringify({ object_id: 'synthetic.contract', row_version: 4, affected_contracts: 1 }), { status: 200 }) },
  );
  const saved: Registry[] = [];
  const user = userEvent.setup();
  mount(config => saved.push(config));
  await user.click(screen.getByRole('button', { name: 'Open editor' }));
  const editor = within(await screen.findByRole('dialog', { name: 'Synthetic editor' }));
  await waitFor(() => expect(api.calls.filter(call => call.path === 'registry/objects/contract/synthetic.contract')).toHaveLength(1));
  await user.clear(editor.getByLabelText('Name'));
  await user.type(editor.getByLabelText('Name'), 'Synthetic renamed');
  await waitFor(() => expect(api.calls.some(call => call.path === 'info')).toBe(true));
  await user.click(editor.getByRole('button', { name: 'Prüfen' }));

  const preview = within(await screen.findByRole('dialog', { name: 'Vertrag synthetic.contract speichern' }));
  const fields = await preview.findByText('Synthetic → Synthetic renamed');
  const effects = await preview.findByText('1 Verträge werden neu bewertet:');
  expect(fields.compareDocumentPosition(effects) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(preview.getByText('synthetic.reader')).toBeInTheDocument();
  const previewCall = api.calls.find(call => call.path.endsWith('/preview'));
  expect(previewCall?.body).toMatchObject({ row_version: 3, payload: { display_name: 'Synthetic renamed' } });
  expect(api.calls.filter(call => call.path === 'registry/objects/contract/synthetic.contract')).toHaveLength(1);

  await user.click(preview.getByRole('button', { name: 'Speichern' }));
  await waitFor(() => expect(saved).toHaveLength(1));
  expect(api.calls.find(call => call.path.endsWith('/save'))?.body).toMatchObject({ preview_id: 'preview-1' });
  expect(asArray(saved[0]!.contracts)[0]).toMatchObject({ display_name: 'Synthetic renamed' });
  expect(api.drafts.size).toBe(0);
  expect(api.calls.some(call => call.path === 'registry/drafts' && call.method === 'POST')).toBe(false);
});

it('names the blocked consumer and links to the required input when preview validation fails', async () => {
  const reader = { ...contract, contract_id: 'synthetic.reader', display_name: 'Beispielverbraucher' };
  const registry = sampleConfig({ contracts: [contract, reader] });
  const api = installFakeApi({ revisions: [{ ...revision, config: registry }] });
  api.routes.push(
    { match: /^info$/, respond: () => new Response(JSON.stringify({ object_storage: true }), { status: 200 }) },
    { match: /^registry\/objects\/contract\/synthetic\.contract$/, method: 'GET', respond: () => new Response(JSON.stringify({ payload: contract, row_version: 3 }), { status: 200 }) },
    { match: /\/preview$/, method: 'POST', respond: () => new Response(JSON.stringify({
      error: 'invalid_request', issues: [{ code: 'disabled_dependency', path: '/inputs/0/ref', object_id: reader.contract_id }],
    }), { status: 422 }) },
  );
  const user = userEvent.setup();
  mount(() => undefined);
  await user.click(screen.getByRole('button', { name: 'Open editor' }));
  const editor = within(await screen.findByRole('dialog', { name: 'Synthetic editor' }));
  await user.type(editor.getByLabelText('Name'), ' changed');
  await waitFor(() => expect(editor.getByRole('button', { name: 'Prüfen' })).toBeEnabled());
  await user.click(editor.getByRole('button', { name: 'Prüfen' }));
  const preview = within(await screen.findByRole('dialog', { name: 'Vertrag synthetic.contract speichern' }));
  expect(await preview.findByText(/Schalte den benötigten Vertrag wieder ein/)).toBeInTheDocument();
  expect(preview.getByRole('link', { name: /Beispielverbraucher/ })).toHaveAttribute('href', '/contracts/view/synthetic.reader?tab=config&edit=1&focus=%2Fcontracts%2F1%2Finputs%2F0%2Fref');
  expect(preview.getByRole('button', { name: 'Speichern' })).toBeDisabled();
});

it('shows the conflict reason when the object changed since its preview', async () => {
  const api = installFakeApi({ revisions: [revision] });
  api.routes.push(
    { match: /^info$/, respond: () => new Response(JSON.stringify({ version: 'b38', api_protocol: 1, object_storage: true, bridge_protocol: 1, config_schema_version: 1, installation_id: 'inst-1', installation_label: 'Test', epoch_id: 'e1', publication_seq: 1, server_time: '2026-01-01T00:00:00Z' }), { status: 200 }) },
    { match: /^registry\/objects\/contract\/synthetic\.contract$/, method: 'GET', respond: () => new Response(JSON.stringify({ payload: contract, row_version: 3 }), { status: 200 }) },
    { match: /\/preview$/, method: 'POST', respond: () => new Response(JSON.stringify({ preview_id: 'preview-1', object_id: 'synthetic.contract', operation: 'update', row_version: 3, changed_fields: ['display_name'], affected_contracts: [], affected_count: 0, findings: [] }), { status: 200 }) },
    { match: /\/save$/, method: 'POST', respond: () => new Response(JSON.stringify({ error: 'object_version_conflict' }), { status: 409 }) },
  );
  const user = userEvent.setup();
  mount(() => undefined);
  await user.click(screen.getByRole('button', { name: 'Open editor' }));
  const editor = within(await screen.findByRole('dialog', { name: 'Synthetic editor' }));
  await user.type(editor.getByLabelText('Name'), ' changed');
  await waitFor(() => expect(api.calls.some(call => call.path === 'info')).toBe(true));
  await user.click(editor.getByRole('button', { name: 'Prüfen' }));
  const preview = within(await screen.findByRole('dialog', { name: 'Vertrag synthetic.contract speichern' }));
  await user.click(await preview.findByRole('button', { name: 'Speichern' }));
  expect(await preview.findByText(/inzwischen geändert/)).toBeInTheDocument();
});
