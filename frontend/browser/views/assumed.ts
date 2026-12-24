import { currentSources, envelope, household, make, type Scenario } from '../household';
import type { View } from './view';

type Json = Record<string, unknown>;
const TV = 'tv.state'; const PLAYING = 'tv.title';
const refused = (id: string) => make(null, { status: 'unknown', quality: 'degraded', reasons: [{ code: 'input_unknown', input: 'state', source_id: id, since: '2027-12-21T07:40:00+01:00' }] });

/** A TV whose status Home Assistant only assumes. The kitchen window stands for a plain consumer type. */
export const assumedScenario = (accepted = false): Scenario => ({
  api: name => name === 'sources/current' ? [...currentSources(), ...[[TV, 'on'], [PLAYING, 'Beispielsendung']].map(([source_id, value]) => ({ source_id, value, forecast_points: 0, availability: 'available', problem: null, assumed: accepted ? 'accepted' : 'refused', received_at: '2027-12-21T08:22:00+01:00', measured_at: null, valid_until: null }))]
    : name === 'ha/entities' ? { items: [{ entity_id: 'media_player.example', display_name: 'Fernseher', area_id: null, area_name: null, current_value: 'on' }], areas: [], next_cursor: null }
    : name === 'diagnostics/contracts/media.tv' ? { registry_revision: 12, input_epoch_id: 'example-epoch', inputs: { contact: accepted ? make('on') : refused(TV) } }
    : undefined,
  config: config => {
    for (const [source_id, display_name] of [[TV, 'Fernseher'], [PLAYING, 'Sendung im Fernseher']] as const) {
      config.sources.push({ source_id, display_name, value_schema: { type: 'string', required: true }, freshness: { mode: 'event_stateful' }, freshness_selection: { kind: 'own', rule: { mode: 'event_stateful' } }, ...(accepted ? { accept_assumed_state: true } : {}) } as Json);
      config.bindings.push({ binding_id: `${source_id}.binding`, source_id, display_name, adapter: { kind: 'ha_state', ha_entity_id: 'media_player.example' } });
    }
    config.contracts.push({ contract_id: 'media.tv', display_name: 'Fernseher an', type_id: 'opening.single_contact', type_version: 1, enabled: true, inputs: [{ name: 'contact', ref: TV }], parameters: {} });
  },
  live: contracts => {
    // Everything else of the household is healthy here: only the assumption needs a person.
    const healthy = household().contracts.map(row => String(row.contract_id));
    for (const id of healthy) for (const field of Object.values(contracts[id]?.fields as Record<string, Json> ?? {})) if (field.quality === 'degraded') Object.assign(field, { status: 'not_applicable', quality: 'healthy', reasons: [] });
    for (const id of healthy) if (contracts[id]) contracts[id].contract_health = 'healthy';
    contracts['media.tv'] = envelope('media.tv', 'opening.single_contact', 1, { value: accepted ? make('open', { since: '2027-12-21T07:40:00+01:00' }) : refused(TV) });
  },
});

const link = `/sources/assumed/${TV}`;
const view = (key: string, path: string, sees: string | RegExp, more: Partial<View> = {}): View => ({ key, path, sees, scenario: assumedScenario(), ...more });
export const assumedViews: View[] = [
  view('vermutung-hinweis', '/', 'Fernseher: Der Wert ist nur vermutet', { light: true }),
  view('vermutung-schalter', link, 'Angenommenen Zustand akzeptieren', { light: true }),
  view('vermutung-pruefen', link, /Vermutete Werte zählen jetzt für: Fernseher, Sendung im Fernseher/, { act: async page => { await page.getByRole('switch', { name: 'Angenommenen Zustand akzeptieren' }).click(); await page.getByRole('checkbox').click(); await page.getByRole('button', { name: 'Prüfen', exact: true }).click(); } }),
  view('vermutung-quelle', `/sources/devices?source_id=${TV}`, 'Vermutungen zählen nicht.'),
  view('vermutung-erlaubt', `/sources/devices?source_id=${TV}`, 'Vermutungen sind erlaubt.', { scenario: assumedScenario(true) }),
  view('vermutung-warum', '/contracts/view/media.tv?why=1', /vermutet den Wert nur/),
  view('vermutung-einzelheiten', '/contracts/view/media.tv/details', 'Wert jetzt'),
];
