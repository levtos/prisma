import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { installFakeApi, reply } from '../../../test/fakeApi';
import { wrap } from '../../../test/harness';
import valid from '../../../test/fixtures/validate-ok.json';
import { describeError, ApiError } from '@/lib/api';
import { BatchSaveDialog } from './BatchSaveDialog';

afterEach(() => vi.unstubAllGlobals());

it('saves again from the same window after the working process ended early', async () => {
  const fake = installFakeApi();
  let attempts = 0;
  fake.routes.push({ match: /^registry\/batch\/preview$/, respond: () => reply(200, { preview_id: 'synthetic-preview', diff: valid.diff, catalog_entries: 2, retention_shortening: [] }) });
  fake.routes.push({ match: /^registry\/batch\/save$/, respond: () => ++attempts === 1 ? reply(500, { error: 'work_worker_failed', failure_reason: 'exit_1' }) : reply(200, { revision: 5 }) });
  const saved = vi.fn();
  const edit = { portable: { preview_id: 'synthetic-plan' } };
  wrap(<BatchSaveDialog edit={edit} revision={4} onClose={() => undefined} onSaved={saved} />);
  const user = userEvent.setup();
  const dialog = within(await screen.findByRole('dialog'));
  const save = dialog.getByRole('button', { name: 'Jetzt speichern' });
  await waitFor(() => expect(save).toBeEnabled());
  await user.click(save);
  expect(await dialog.findByText('Prisma wurde dabei unterbrochen. Es wurde nichts geändert. Versuche es gleich noch einmal.')).toBeVisible();
  await waitFor(() => expect(save).toBeEnabled());
  await user.click(save);
  await waitFor(() => expect(saved).toHaveBeenCalledOnce());
  const numbers = fake.calls.filter(call => call.path === 'registry/batch/save').map(call => (call.body as { request_id: string }).request_id);
  expect(new Set(numbers).size).toBe(2);
});

it('says in plain words that the database refuses this address', () => {
  const error = new ApiError(500, 'work_worker_failed', [], 'technical');
  error.failureReason = 'database_address_refused';
  expect(describeError(error)).toBe('Die Datenbank lässt Prisma über diese Adresse nicht hinein. Im Systemzustand siehst du, ob die Verbindung wieder steht.');
});
