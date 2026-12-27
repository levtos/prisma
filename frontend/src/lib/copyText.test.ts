import { afterEach, expect, it, vi } from 'vitest';
import { copyText } from './copyText';

afterEach(() => vi.unstubAllGlobals());

it('writes the exact plugin identifier through the Clipboard API', async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal('navigator', { clipboard: { writeText } });
  expect(await copyText('Lamp.Reading_1')).toBe(true);
  expect(writeText).toHaveBeenCalledWith('Lamp.Reading_1');
});

it('does not select hidden keys when clipboard access is denied', async () => {
  vi.stubGlobal('navigator', { clipboard: { writeText: vi.fn().mockRejectedValue(new Error()) } });
  expect(await copyText('synthetic-key')).toBe(false);
  expect(window.getSelection()?.toString()).toBe('');
});
