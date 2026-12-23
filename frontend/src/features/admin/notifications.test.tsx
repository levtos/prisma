import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import type { JsonObject } from '@/lib/json';
import NotificationsPage from './NotificationsPage';

const mocks = vi.hoisted(() => ({ ensureDraft: vi.fn().mockResolvedValue(undefined), editAndSave: vi.fn().mockResolvedValue(undefined) }));
vi.mock('@/features/authoring/WorkingDocument', () => ({ useWorkingDocument: () => ({ ...mocks, saving: false }) }));
vi.mock('@/features/authoring/useAuthoringSource', () => ({ useAuthoringSource: () => ({ editable: true, loading: false, config: { config_schema_version: 1, sources: [], contracts: [] } }) }));

describe('notification settings', () => {
  it('shows separate axes, minute hints and a preview; edits only the working draft', async () => {
    const user = userEvent.setup(); render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><NotificationsPage /></MemoryRouter></QueryClientProvider>);
    // #323: one reason at a time, in minutes, edited on the page; the example replaces the old preview.
    expect(screen.getByRole('heading', { level: 1, name: 'Wann soll ich Bescheid sagen?' })).toBeInTheDocument();
    expect(screen.getByLabelText('Frühestens wieder nach Minuten')).toHaveValue(5);
    expect(screen.getByText('Es wird dabei keine Nachricht gesendet.')).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('Grund'), 'configuration');
    expect(screen.getByLabelText('Frühestens wieder nach Minuten')).toHaveValue(5);
    expect(screen.getByRole('checkbox', { name: 'Bescheid sagen' })).not.toBeChecked();
    await user.selectOptions(screen.getByLabelText('Grund'), 'signal');
    const delay = screen.getByLabelText('Zuerst warten · Sekunden');
    await user.clear(delay); await user.type(delay, '120'); // #309: the first wait is entered in seconds
    expect(mocks.ensureDraft).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Prüfen' }));
    const editor = screen.getByRole('dialog', { name: 'Meldungen prüfen' });
    expect(mocks.ensureDraft).not.toHaveBeenCalled();
    await user.click(within(editor).getByRole('button', { name: 'In Entwurf speichern' }));
    expect(mocks.ensureDraft).toHaveBeenCalledOnce();
    expect(mocks.editAndSave).toHaveBeenCalledOnce();
    const update = mocks.editAndSave.mock.lastCall![0] as (config: JsonObject) => JsonObject;
    expect(update({ config_schema_version: 1, sources: [], contracts: [] })).toMatchObject({ config_schema_version: 2, notifications: { signal: { debounce_s: 120 }, configuration: { enabled: false } } });
  });
});
