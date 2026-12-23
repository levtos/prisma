import type { View } from './view';

/** Package 6 (#309), part A: starting a flow again, step by step. */
const ID = 'sleep.mika.flow';
const preview = {
  contract_id: ID, allowed: true, reason: '', initial: 'awake', current_state: 'awake', previous_episode: null, registry_revision: 12, state_token: 'example',
  direct_contracts: ['sleep.mika.state'], indirect_contracts: [], external_automations_known: false, server_time: '2027-12-21T08:22:00+01:00',
};

export const restartViews: View[] = [{
  key: 'ablauf-neu', path: `/settings/diagnostics?contract=${ID}`, sees: 'Das passiert',
  scenario: {
    live: live => { live[ID]!.state_machine = { manual_restart: true }; },
    api: name => name === `manual-restarts/preview/${ID}` ? preview : undefined,
  },
  act: page => page.getByRole('button', { name: /Ablauf neu starten/ }).first().click(),
}];
