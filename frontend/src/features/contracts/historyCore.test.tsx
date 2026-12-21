import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it } from 'vitest';
import type { Envelope } from '@/lib/types';
import { ContractHistory } from './ContractHistory';
import { coreFields } from './outputPresentation';
import { installFakeApi, reply } from '../../../test/fakeApi';

const known = (value: unknown) => ({ status: 'known', value, quality: 'good', reasons: [], evidence: [] });
beforeEach(() => localStorage.clear());

it('picks the core values per contract type and falls back to the first value', () => {
  expect(coreFields('sleep.flow', ['since_at', 'value', 'next_wake_start', 'status'])).toEqual(['value', 'next_wake_start']);
  expect(coreFields('test.echo', ['alpha', 'value', 'beta'])).toEqual(['value']);
  expect(coreFields('test.echo', ['alpha', 'beta'])).toEqual(['alpha']);
});

it('shows the core values by default, the rest on request, and goes back with "Nur Kernwerte"', async () => {
  const fake = installFakeApi();
  fake.routes.push({ match: /^history\/query\//, respond: () => reply(200, { items: [], next_cursor: null }) });
  const time = new Date().toISOString();
  const envelope = { contract_id: 'synthetic.sleep', type: { id: 'sleep.flow', version: 2 }, enabled: true, available: true, contract_health: 'healthy', computed_at: time, published_at: time, publication_seq: 1, registry_revision: 1, epoch_id: 'e',
    fields: { value: known('awake'), next_wake_start: known(time), since_at: known(time), status: known('ok') } } as unknown as Envelope;
  const schema = Object.fromEntries(['value', 'next_wake_start', 'since_at', 'status'].map(name => [name, { type: 'text', required: false, physical_state: false }]));
  render(<QueryClientProvider client={new QueryClient()}><ContractHistory envelope={envelope} stale={false} fields={schema as never} /></QueryClientProvider>);
  const toggles = () => screen.getAllByRole('button').filter(button => button.hasAttribute('aria-expanded'));
  expect(toggles()).toHaveLength(2);
  await userEvent.click(screen.getByRole('button', { name: 'Weitere Werte' }));
  expect(toggles()).toHaveLength(4);
  await userEvent.click(screen.getByRole('button', { name: 'Nur Kernwerte' }));
  expect(toggles()).toHaveLength(2);
});
