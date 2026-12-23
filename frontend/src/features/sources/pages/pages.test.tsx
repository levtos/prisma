import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { expect, it } from 'vitest';
import { t } from '@/i18n';
import type { Registry } from '@/lib/types';
import type { SourceItem } from './model';
import { RefreshAsking } from './RefreshAsking';

const item = { id: 'source.window', name: 'Fenster in der Küche' } as SourceItem;
const config = { contracts: [
  { contract_id: 'synthetic.asked', display_name: 'Fenster prüfen', refresh_plan: { trigger_ref: 'synthetic.trigger.value', targets: ['source.window'], attempt_offsets_s: [0, 10], window_s: 60, cooldown_s: 600 } },
  { contract_id: 'synthetic.trigger', display_name: 'Jemand kommt heim' },
] } as unknown as Registry;
const show = (sourceIds: string[]) => render(<MemoryRouter><RefreshAsking config={config} items={[item]} sourceIds={sourceIds} /></MemoryRouter>);

it('shows read only who asks again, how often and with which pause, with the way to the setting', () => {
  show(['source.window']);
  const link = screen.getByRole('link', { name: /Fenster prüfen/ });
  expect(link).toHaveAttribute('href', '/contracts/view/synthetic.asked?edit=1');
  expect(link).toHaveTextContent('Sobald „Jemand kommt heim“ zutrifft. 2 Versuche: sofort, nach 10 Sekunden. Spätestens nach 1 Minute ist Schluss. Ein neuer Durchlauf frühestens 10 Minuten nach dem Beginn.');
  expect(screen.queryByRole('spinbutton')).toBeNull();
  expect(link.textContent).not.toContain('synthetic.');
});

it('says in one sentence that no contract asks again', () => {
  show(['source.other']);
  expect(screen.getByText(t('ux.refresh.noneOne'))).toBeInTheDocument();
  expect(screen.queryByRole('link')).toBeNull();
});
