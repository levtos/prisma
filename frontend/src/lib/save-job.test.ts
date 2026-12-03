import { beforeEach, expect, it, vi } from 'vitest';
import { api, ApiError } from './api';
import { pendingSaveJobs, saveJob } from './save-job';

vi.mock('./api', async importOriginal => {
  const original = await importOriginal<typeof import('./api')>();
  return { ...original, api: vi.fn() };
});

const id = '18b0fb50-05bc-4ab8-9d65-a3b594210a76';

beforeEach(() => {
  sessionStorage.clear();
  vi.mocked(api).mockReset();
});

it('looks up the same durable save when its HTTP response is lost', async () => {
  vi.mocked(api).mockRejectedValueOnce(new ApiError(0, 'network_error', [], ''));
  vi.mocked(api).mockImplementationOnce(async (_path, options) => {
    expect(pendingSaveJobs()).toEqual([id]);
    options?.onWork?.('committing');
    return { revision: 2 };
  });

  const phase = vi.fn();
  expect(await saveJob('registry/batch/save', id, { request_id: id }, phase)).toEqual({ revision: 2 });
  expect(vi.mocked(api).mock.calls.map(([path]) => path)).toEqual([
    'registry/batch/save', `work/jobs/${id}/result`,
  ]);
  expect(phase.mock.calls.flat()).toEqual(['waiting', 'reconnecting', 'committing', 'finished']);
  expect(pendingSaveJobs()).toEqual([]);
});

it('surfaces a domain conflict from the durable receipt', async () => {
  const conflict = new ApiError(409, 'object_version_conflict', [], '');
  vi.mocked(api).mockRejectedValueOnce(new ApiError(0, 'network_error', [], ''));
  vi.mocked(api).mockRejectedValueOnce(conflict);

  await expect(saveJob('registry/batch/save', id, { request_id: id })).rejects.toBe(conflict);
  expect(pendingSaveJobs()).toEqual([]);
}
);
