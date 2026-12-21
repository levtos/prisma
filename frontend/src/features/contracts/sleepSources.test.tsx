import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { SleepSources } from './SleepSources';

it('offers the wake signal import as a Prisma button with an explanation, not as a bare file field', async () => {
  const { container } = render(<div role="toolbar"><SleepSources contractId="sleep.flow" /></div>);
  const button = screen.getByRole('button', { name: 'Wecksignale aus Datei zuordnen' });
  expect(button).toHaveAccessibleDescription(/kleine Datei mit den Wecksignalen/);
  const file = container.querySelector<HTMLInputElement>('input[type="file"]')!;
  expect(file).toHaveAttribute('aria-hidden', 'true');
  expect(file).toHaveClass('sr-only');
  expect(screen.queryByText(/Keine ausgewählt/)).not.toBeInTheDocument();
});

it('refuses a file that is too large with one sentence at the button', async () => {
  const { container } = render(<SleepSources contractId="sleep.flow" />);
  await userEvent.upload(container.querySelector<HTMLInputElement>('input[type="file"]')!, new File(['x'.repeat(5000)], 'signals.json', { type: 'application/json' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Die Datei passt nicht zu deinen aktiven Quellen.');
});
