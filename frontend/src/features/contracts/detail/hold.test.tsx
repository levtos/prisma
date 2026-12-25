import { useState } from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { changeLines } from '@/features/changes/words';
import { HoldField, suggestedHold } from './HoldField';

function Page({ first, suggested }: { first: number | null; suggested: number | null }) {
  const [value, setValue] = useState(first);
  return <><HoldField value={value} onChange={setValue} suggested={suggested} /><output>{String(value)}</output></>;
}

it('chooses how long a yes stays, with the proven time as a proposal only', async () => {
  const user = userEvent.setup(); const { unmount } = render(<Page first={null} suggested={suggestedHold('device.active', 'Kaffeemaschine läuft')} />);
  const field = screen.getByRole('combobox', { name: 'Wie lange gilt „Ja“ nach dem letzten Signal weiter?' });
  expect(field).toHaveDisplayValue('Gar nicht'); expect(screen.getByRole('status')).toHaveTextContent('null');
  expect(screen.getByText(/Mein Vorschlag: 2 Stunden\./)).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Vorschlag nehmen' }));
  expect(screen.getByRole('status')).toHaveTextContent('7200'); expect(field).toHaveDisplayValue('2 Stunden');
  expect(screen.getByText('„Ja“ gilt sofort. „Nein“ kommt erst, wenn das Signal 2 Stunden lang weg war.')).toBeVisible(); expect(screen.queryByText(/Mein Vorschlag/)).toBeNull();
  await user.selectOptions(field, 'Eigene Zeit'); const own = screen.getByRole('textbox', { name: /Eigene Zeit/ });
  await user.clear(own); await user.type(own, '3'); expect(screen.getByRole('status')).toHaveTextContent('10800');
  await user.selectOptions(field, 'Gar nicht'); expect(screen.getByRole('status')).toHaveTextContent('null'); unmount();
  render(<Page first={200} suggested={null} />); expect(screen.getByRole('combobox', { name: /Wie lange gilt/ })).toHaveDisplayValue('Eigene Zeit');
});

it('knows the proven times and names a change in a sentence', () => {
  expect(suggestedHold('climate.shower_active', 'Bad')).toBe(180); expect(suggestedHold('device.active', 'Wird geduscht?')).toBeNull(); expect(suggestedHold('device.active', 'Dusche')).toBe(180);
  expect(suggestedHold('device.active', 'Trockner')).toBeNull();
  const config = (hold_s?: number) => ({ contracts: [{ contract_id: 'x', display_name: 'Kaffeemaschine', type_id: 'device.active', type_version: 1, ...(hold_s ? { hold_s } : {}) }] });
  expect(changeLines(config(), config(7200), [])[0]!.sub).toBe('„Ja“ gilt nach dem letzten Signal weiter: Gar nicht → 2 Stunden');
});
