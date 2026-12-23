import { WAKE_SETTINGS, type Scenario } from '../household';
import type { View } from './view';

type Json = Record<string, unknown>;
const at = (day: number, clock = '07:00') => `2027-12-${day}T${clock}:00+01:00`;
const read = (name: string, fetched: string, expires: string, error: string | null = null) => ({ binding_id: `${name}.binding`, source_id: name, fetched_at: fetched, expires_at: expires, error_code: error, coverage: null });
const WINDOW = { timezone: 'Europe/Berlin', past_days: 2, future_days: 14 };

/** A second calendar for holidays and words as in the approved picture. */
function mailbox(statuses: Json[], day: Json, more: readonly (readonly [string, string])[] = []): Scenario {
  return {
    api: name => name === 'sources/calendar-status' ? statuses : name === 'sources/calendar-day' ? day : undefined,
    config: config => {
      const value = config as unknown as { sources: Json[]; bindings: Json[]; contracts: Json[] };
      for (const [id, label] of [['calendar.main', ''], ['calendar.holidays', 'Feiertage'], ...more] as const) {
        if (label) value.sources.push({ ...value.sources.find(row => row.source_id === 'calendar.main'), source_id: id, display_name: label, physical_source_key: id });
        const binding = { binding_id: `${id}.binding`, source_id: id, adapter: { kind: 'ha_calendar', ha_entity_id: id.replace('.', '.example_'), window: WINDOW, refresh_s: 1800, max_age_s: 1800 } };
        const index = value.bindings.findIndex(row => row.source_id === id);
        if (index < 0) value.bindings.push(binding); else value.bindings[index] = binding;
      }
      const flow = value.contracts.find(row => row.type_id === 'sleep.flow')!;
      flow.parameters = { wake_settings: { ...WAKE_SETTINGS, vacation_pattern: ['*Urlaub*'], sick_pattern: ['*Krank*'], absent_pattern: [], calendar_skip_titles: ['Frei', 'Auszeit'] } };
    },
  };
}

const OLD = read('calendar.main', at(20), at(21));
const HOLIDAYS = read('calendar.holidays', at(21), at(28));
const unknown = mailbox([OLD, HOLIDAYS], { date: '2027-12-22', status: 'unknown', kinds: [], source_id: 'calendar.main' });
const absent = mailbox([read('calendar.main', at(21), at(28)), HOLIDAYS], { date: '2027-12-23', status: 'known', kinds: ['absent', 'vacation'], source_id: null });
// All four states of a read side by side: current, still valid, too old, never read.
const states = mailbox([read('calendar.main', at(21), at(21, '10:00'), 'fetch_failed'), HOLIDAYS, read('calendar.school', at(19), at(20))], { date: '2027-12-22', status: 'known', kinds: ['workday'], source_id: null }, [['calendar.school', 'Schulkalender'], ['calendar.club', 'Vereinskalender']]);

const view = (key: string, path: string, sees: string | RegExp, scenario: Scenario = unknown, more: Partial<View> = {}): View => ({ key, path: `/mailbox/calendar${path}`, sees, scenario, ...more });

export const mailboxViews: View[] = [
  view('kalender', '', 'Noch unbekannt', unknown, { light: true }),
  view('kalenderquelle', '/source?id=calendar.main', 'Wie viele Tage zurück?'),
  view('kalendertag', '/day?date=2027-12-23', 'Warum?', absent),
  view('kalenderstatus', '/status', 'Kalender hinzufügen', states),
  view('urlaub', '/words/urlaub', 'Ein Stern steht für beliebigen Text.'),
  view('krank', '/words/krank', 'Ein Stern steht für beliebigen Text.'),
  view('abwesend', '/words/abwesend', 'Ein Stern steht für beliebigen Text.'),
  view('wort-loeschen', '/words/urlaub', 'Letztes Wort entfernen?', unknown, { act: page => page.getByRole('button', { name: 'Wort entfernen' }).click() }),
  view('altwort', '/assign?word=Auszeit', /Wohin gehört/),
];
