import { readFileSync } from 'node:fs';
import type { Page } from '@playwright/test';
import type { HistoryItem } from '../src/lib/types';
import type { Cause } from '../src/features/contracts/historyChanges';
import { changesFrom } from '../test/historyServer';

/**
 * An invented household for the browser checks (UX part 1, #322). Every name,
 * value and time is made up. The day phases follow the real rule (solar.py) with
 * the invented sun times of the approved click model.
 */
type Json = Record<string, unknown>;
export const NOW = '2027-12-21T08:23:00+01:00';
const read = (path: string) => JSON.parse(readFileSync(path, 'utf8'));
const SUN = read('browser/fixtures/sun-2027.json') as [string, string, string][];
export const PHASES = ['early_morning', 'morning', 'late_morning', 'forenoon', 'midday', 'afternoon', 'late_afternoon', 'early_evening', 'evening', 'late_evening', 'early_night', 'night'];
const STANDARD = [[110, 111, 110, 111, 126, 142, 72, 71, 142, 89, 89, 267], [1, 1, 1, 1.2, 1.4, 0.7, 0.7, 1, 1, 1, 2.6, 1.4], [188, 126, 157, 54, 54, 108, 107, 108, 354, 61, 61, 62]];
const FORMS = ['summer', 'transition', 'winter'];
const ANCHORS = [[0, 9], [1, 8], [3, 6]] as const;
const MINUTE = 60_000;

const summerTime = (at: number) => { const year = new Date(at).getUTCFullYear(); const last = (month: number) => { const day = new Date(Date.UTC(year, month + 1, 0, 1)); day.setUTCDate(day.getUTCDate() - day.getUTCDay()); return day.getTime(); }; return at >= last(2) && at < last(9); };
export function berlin(at: number): string { const offset = summerTime(at) ? 2 : 1; return `${new Date(at + offset * 3_600_000).toISOString().slice(0, 19)}+0${offset}:00`; }
const local = (date: string, clock: string) => { const guess = Date.parse(`${date}T${clock}:00+01:00`); return summerTime(guess) ? guess - 3_600_000 : guess; };
const shift = (date: string, days: number) => new Date(Date.parse(`${date}T12:00:00Z`) + days * 86_400_000).toISOString().slice(0, 10);
const BY_DAY = new Map(SUN.map(row => [row[0].slice(5), row]));
const known = new Map<string, readonly [number, number]>();
const sun = (date: string) => { let times = known.get(date); if (!times) { const row = BY_DAY.get(date.slice(5)) ?? BY_DAY.get('02-28')!; times = [local(date, row[1]), local(date, row[2])]; known.set(date, times); } return times; };
function season(date: string): number {
  const day = (Date.parse(`${date}T12:00:00Z`) - Date.parse(`${date.slice(0, 4)}-03-20T21:00:00Z`)) / 86_400_000;
  return Math.max(-1, Math.min(1, Math.sin(2 * Math.PI * day / 365.24)));
}
const weightsOf = (parameters: Record<string, number> = {}) => STANDARD.map((row, form) => row.map((part, index) => parameters[`${FORMS[form]}_${index}`] ?? part));
function boundary(date: string, index: number, weights: number[][]): number {
  const start = (form: number) => {
    const [first, evening] = ANCHORS[form]!; const row = weights[form]!;
    const daytime = index >= first && index < evening; const night = daytime || index >= first ? date : shift(date, -1);
    const [from, to] = daytime ? sun(date) : [sun(night)[1], sun(shift(night, 1))[0]];
    const parts = daytime ? row.slice(0, evening - first) : row.slice(evening - first); const position = daytime ? index - first : (index - evening + 12) % 12;
    const total = parts.reduce((sum, part) => sum + part, 0);
    return from + (to - from) * parts.slice(0, position).reduce((sum, part) => sum + part, 0) / total;
  };
  const share = season(date); const base = start(1); const other = start(share > 0 ? 0 : 2);
  return base + (other - base) * Math.abs(share);
}
export function dayPlan(date: string, parameters?: Record<string, number>) {
  const weights = weightsOf(parameters);
  const starts = [...PHASES.map((_, index) => boundary(date, index, weights)), boundary(shift(date, 1), 0, weights)].map(at => Math.round(at / 1000) * 1000);
  const [rise, set] = sun(date);
  return { available: true, kind: 'day', date, standard: STANDARD, sunrise: berlin(rise), sunset: berlin(set), season: season(date), phases: PHASES.map((phase, index) => ({ index, phase, main: index < 3 ? 'morning' : index < 7 ? 'day' : index < 11 ? 'evening' : 'night', start: berlin(starts[index]!), end: berlin(starts[index + 1]!), minutes: Math.round((starts[index + 1]! - starts[index]!) / MINUTE * 10) / 10 })) };
}
export function yearPlan(year: number, parameters?: Record<string, number>) {
  const best = PHASES.map(phase => ({ phase }) as Json); const problems: { date: string; phase: string; minutes: number }[] = [];
  let days = 0;
  for (let date = `${year}-01-01`; date.startsWith(String(year)); date = shift(date, 1)) {
    days += 1;
    for (const row of dayPlan(date, parameters).phases) {
      const wall = Number(row.start.slice(11, 13)) * 60 + Number(row.start.slice(14, 16)) + (row.start.slice(0, 10) > date ? 1440 : 0); const target = best[row.index]!;
      for (const [key, value, sign] of [['earliest', wall, 1], ['latest', wall, -1], ['shortest', row.minutes, 1], ['longest', row.minutes, -1]] as const) { const known = target[key] as { value: number } | undefined; if (!known || sign * value < sign * known.value) target[key] = { date, value }; }
      if (row.minutes < 30) problems.push({ date, phase: row.phase, minutes: row.minutes });
    }
  }
  return { available: true, kind: 'year', year, minimum_minutes: 30, days, phases: best, clock_changes: SUN.map(row => `${year}${row[0].slice(4)}`).filter(date => summerTime(local(date, '00:00')) !== summerTime(local(shift(date, 1), '00:00'))), problem_count: problems.length, problems: problems.slice(0, 50), ok: !problems.length };
}

/* Definitions come from the published template files, so labels and fields are the real ones. */
function templates(path: string): Json[] {
  const found: Json[] = [];
  const visit = (value: unknown) => { if (Array.isArray(value)) value.forEach(visit); else if (value && typeof value === 'object') { const row = value as Json; if (row.type_id && row.schema) found.push(row); else Object.values(row).forEach(visit); } };
  visit(read(`../examples/${path}`));
  return found;
}
const wanted: [string, string, number][] = [['presence-templates-v1.json', 'presence.location', 1], ['presence-templates-v1.json', 'presence.household_occupied', 1], ['completion-templates-v1.json', 'climate.room_temperature', 1], ['sleep-templates-v3.json', 'sleep.flow', 3], ['sleep-templates-v1.json', 'sleep.state_view', 2], ['sleep-templates-v1.json', 'wake.plan_view', 1], ['sleep-templates-v3.json', 'day.context_at', 4], ['solar-templates-v2.json', 'day.phase', 2], ['media-templates-v1.json', 'media.tv_usage', 1], ['time-templates-v1.json', 'sun.elevation', 1], ['presence-templates-v1.json', 'presence.distance_band', 1], ['completion-templates-v1.json', 'climate.shower_active', 1]];
const definitions = wanted.map(([file, id, version]) => templates(file).find(row => row.type_id === id && row.type_version === version)!);

export const contract = (contract_id: string, display_name: string, type_id: string, type_version: number, inputs: [string, string][] = [], more: Json = {}) => ({ contract_id, display_name, type_id, type_version, enabled: true, inputs: inputs.map(([name, ref]) => ({ name, ref })), parameters: {}, ...more });
const source = (source_id: string, display_name: string, type: string, more: Json = {}) => ({ source_id, display_name, value_schema: { type, required: true, ...(more.unit ? { unit: more.unit } : {}) }, freshness: { maximum_age_seconds: 900, mode: 'periodic_ttl', interval_s: 900 }, freshness_selection: source_id.startsWith('sensor.window') ? { kind: 'shared', template_id: CONTACTS } : { kind: 'own' } });
const binding = (source_id: string, display_name: string) => ({ binding_id: `${source_id}.binding`, source_id, display_name, adapter: source_id.startsWith('calendar') ? { kind: 'ha_calendar', ha_entity_id: `calendar.${source_id.split('.')[1]}`, window: { past_days: 1, future_days: 14 }, max_age_s: 3600 } : { kind: 'ha_state', ha_entity_id: `sensor.${source_id.replaceAll('.', '_')}` } });
export const WAKE_SETTINGS = {
  profiles: { weekday: { id: 'weekday', label: 'Werktag', wake_time: '06:45', wake_window_minutes: 5, minimum_sleep_minutes: null, provisional_lead_minutes: null }, weekend: { id: 'weekend', label: 'Freier Tag', wake_time: '08:30', wake_window_minutes: 5, minimum_sleep_minutes: 420, provisional_lead_minutes: null } },
  rules: [] as Json[],
  manual_holiday_intervals: [], calendar_skip_titles: ['Frei'], calendar_wake_pattern: 'Wecken\\s+(?P<time>\\d{1,2}:\\d{2})', routine_duration_minutes: 60, calendar_conflict_behavior: 'warn_only', holiday_behavior: 'weekend_profile', wake_floor: '06:00', vacation_pattern: ['*Urlaub*'], sick_pattern: ['*Krank*'], absent_pattern: ['*Auszeit*'], version: 1,
};
/** Two own rules that can both fit one day. */
export const TWO_RULES: Json[] = [{ id: 'rule-holiday', name: 'Feiertag', enabled: true, day_kinds: ['holiday'], action: 'skip', wake_time: null }, { id: 'rule-weekend', name: 'Wochenende', enabled: true, day_kinds: ['holiday', 'weekend'], action: 'wake', wake_time: '09:00' }];
const CONTACTS = 'freshness.contacts';
export function household() {
  const sources = [source('sensor.window.kitchen', 'Kontakt in der Küche', 'enum'), source('sensor.window.bedroom', 'Kontakt im Schlafzimmer', 'enum'), source('sensor.window.bath', 'Kontakt im Bad', 'enum'), source('sensor.door.flat', 'Kontakt an der Wohnungstür', 'enum'), source('sensor.bath.temperature', 'Fühler im Bad', 'number', { unit: '°C' }), source('calendar.main', 'Hauptkalender', 'json'), source('phone.mika', 'Telefon von Mika', 'enum'), { ...source('wake.mika.day', 'Wecktag von Hand', 'object'), origin: 'manual', manual_structured_schema: 'wake_exception_v1' }];
  const contracts = [
    contract('presence.household', 'Anwesenheit', 'presence.household_occupied', 1, [['location', 'presence.mika.location.value']]),
    contract('presence.mika.location', 'Aufenthalt', 'presence.location', 1, [['phone', 'phone.mika']]),
    contract('sleep.mika.flow', 'Schlafablauf (intern)', 'sleep.flow', 3, [['appointments', 'calendar.main'], ['manual_exception', 'wake.mika.day']], { parameters: { wake_settings: WAKE_SETTINGS } }),
    contract('sleep.mika.state', 'Schlafablauf', 'sleep.state_view', 2, [['flow', 'sleep.mika.flow.value']]),
    contract('wake.mika.plan', 'Weckplan', 'wake.plan_view', 1, [['flow', 'sleep.mika.flow.value'], ['calendar', 'calendar.main']]),
    contract('day.kind', 'Art des Tages', 'day.context_at', 4, [['calendar', 'calendar.main']]),
    contract('opening.kitchen', 'Fenster in der Küche', 'opening.single_contact', 1, [['contact', 'sensor.window.kitchen']]),
    contract('opening.bedroom', 'Fenster im Schlafzimmer', 'opening.single_contact', 1, [['contact', 'sensor.window.bedroom']]),
    contract('opening.bath', 'Fenster im Bad', 'opening.single_contact', 1, [['contact', 'sensor.window.bath']]),
    contract('opening.flat', 'Fenster', 'opening_zone.facts', 1, [['member_1', 'opening.kitchen.value'], ['member_2', 'opening.bedroom.value'], ['member_3', 'opening.bath.value']]),
    contract('opening.door', 'Wohnungstür', 'opening.single_contact', 1, [['contact', 'sensor.door.flat']]),
    contract('climate.bath.temperature', 'Temperatur im Bad', 'climate.room_temperature', 1, [['temperature', 'sensor.bath.temperature']]),
    contract('climate.heating', 'Heizung', 'media.tv_usage', 1, [['window', 'opening.flat.any_open']]),
    contract('day.phase', 'Tagesphase', 'day.phase', 2, []),
  ];
  return { config_schema_version: 1, freshness_templates: [{ template_id: CONTACTS, display_name: 'Kontakte', rule: { mode: 'periodic_ttl', interval_s: 900 } }], dependencies: [], catalogs: [], sources, bindings: sources.filter(item => !('origin' in item)).map(item => binding(item.source_id, item.display_name)), contracts, definitions } as Json & { contracts: Json[]; sources: Json[]; bindings: Json[] };
}

interface FieldOptions { status?: string; quality?: string; since?: string; reasons?: Json[]; held?: string }
const field = (value: unknown, { status = 'valid', quality = 'healthy', since, reasons = [], held }: FieldOptions = {}) => ({ status, value, quality, since_at: since ?? null, measured_at: '2027-12-21T08:22:00+01:00', held_until: held ?? null, reasons, evidence: [] });
const gone = (code: string, input: string) => ({ status: 'unknown', quality: 'degraded', reasons: [{ code, input, source_id: input, since: '2027-12-20T21:10:00+01:00' }] });
export function envelope(contract_id: string, type: string, version: number, fields: Record<string, ReturnType<typeof field>>, more: Json = {}): Json {
  const degraded = Object.values(fields).some(item => item.quality === 'degraded');
  return { contract_id, type: { id: type, version }, enabled: true, contract_health: degraded ? 'degraded' : 'healthy', fields, available: !degraded, state_machine: null, computed_at: '2027-12-21T08:22:00+01:00', published_at: '2027-12-21T08:22:00+01:00', publication_seq: 70, registry_revision: 12, epoch_id: 'example-epoch', ...more };
}
export const make = field;
export function liveValues(now = NOW): Record<string, Json> {
  const at = Date.parse(now); const date = berlin(at).slice(0, 10); let plan = dayPlan(date); if (at < Date.parse(plan.phases[0]!.start)) plan = dayPlan(shift(date, -1));
  const phase = plan.phases.find(row => at >= Date.parse(row.start) && at < Date.parse(row.end))!;
  const calendar = gone('calendar_coverage_missing', 'calendar.main');
  const today = (clock: string) => `2027-12-21T${clock}:00+01:00`;
  const sleep = { value: field('awake', { since: today('07:10') }), sleep_context_active: field(false), entry_origin: field('interaction'), since_at: field(today('07:10')), episode_active: field(false), episode_started_at: field('2027-12-21T00:14:00+01:00'), sleep_started_at: field('2027-12-21T00:14:00+01:00'), deadline_at: field(null, { status: 'not_applicable' }), last_action_origin: field('interaction') };
  return Object.fromEntries([
    envelope('presence.household', 'presence.household_occupied', 1, { value: field(true, { since: today('06:48') }) }),
    envelope('presence.mika.location', 'presence.location', 1, { value: field('home', { since: today('06:48') }) }),
    envelope('sleep.mika.flow', 'sleep.flow', 3, sleep),
    envelope('sleep.mika.state', 'sleep.state_view', 2, { ...sleep, wake_next_wake_start: field(null, calendar) }),
    envelope('wake.mika.plan', 'wake.plan_view', 1, { status: field(null, calendar), next_wake_start: field(null, calendar), plan_date: field('2027-12-22'), window_start: field(null, calendar), window_end: field(null, calendar), decision: field(null, calendar), minimum_sleep_applied: field(false) }),
    envelope('day.kind', 'day.context_at', 4, { value: field(null, calendar), workday: field(null, calendar) }),
    envelope('opening.kitchen', 'opening.single_contact', 1, { value: field('open', { since: today('08:02') }) }),
    envelope('opening.bedroom', 'opening.single_contact', 1, { value: field('closed', { since: today('06:30') }) }),
    envelope('opening.bath', 'opening.single_contact', 1, { value: field('closed', { since: today('06:55') }) }),
    envelope('opening.flat', 'opening_zone.facts', 1, { any_open: field(true, { since: today('08:02') }), any_tilted: field(false), unclear: field(false), any_held: field(false), all_closed: field(false) }),
    envelope('opening.door', 'opening.single_contact', 1, { value: field('closed', { since: today('07:12') }) }),
    envelope('climate.bath.temperature', 'climate.room_temperature', 1, { value: field(21.3, { since: today('08:20') }) }),
    envelope('climate.heating', 'media.tv_usage', 1, { value: field(null, { status: 'not_applicable' }) }),
    envelope('day.phase', 'day.phase', 2, { value: field(phase.phase), main: field(phase.main), start: field(phase.start), end: field(phase.end) }),
  ].map(item => [item.contract_id as string, item]));
}

export interface Scenario {
  now?: string;
  config?: (config: ReturnType<typeof household>) => void;
  live?: (contracts: Record<string, Json>) => void;
  /** Loses the connection after the first answers. */
  dropped?: boolean;
  /** Answers one request instead of the standard answer; a number is an HTTP error. */
  api?: (name: string, body: Json | null, url: URL) => unknown;
  history?: Json[];
  connected?: boolean;
  service?: Json;
}
const ROOMS: Record<string, [string, string]> = { 'opening.kitchen': ['kitchen', 'Küche'], 'opening.bedroom': ['bedroom', 'Schlafzimmer'], 'opening.bath': ['bath', 'Bad'], 'climate.bath.temperature': ['bath', 'Bad'], 'opening.door': ['hall', 'Flur'] };
const CATEGORY = (id: string) => id.startsWith('presence') ? 'presence' : /^(sleep|wake)/.test(id) ? 'sleep_wake' : id.startsWith('opening') ? 'openings' : id.startsWith('climate') ? 'climate' : id.startsWith('day') ? 'time' : 'other';

export async function openHousehold(page: Page, scenario: Scenario = {}) {
  const now = scenario.now ?? NOW;
  await page.clock.setFixedTime(new Date(now));
  const config = household(); scenario.config?.(config);
  const contracts = liveValues(now); scenario.live?.(contracts);
  const capabilities = read('test/fixtures/capabilities.json') as Json & { types: unknown[] };
  capabilities.types = [...capabilities.types, ...read('browser/fixtures/package-types.json')];
  const active = { revision: 12, checksum: 'example', config, created_at: '2027-12-20T18:00:00+01:00' };
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url()); const name = url.pathname.split('/api/v1/')[1]!; let body: Json | null = null;
    try { body = route.request().postDataJSON() as Json; } catch { /* no JSON body */ }
    let data: unknown = await scenario.api?.(name, body, url);
    if (typeof data === 'number') { await route.fulfill({ status: data, contentType: 'application/json', body: JSON.stringify({ error: 'unavailable' }) }); return; }
    if (data === undefined) {
      const id = decodeURIComponent(name.split('/').at(-1)!);
      data = name === 'setup/status' ? { phase: 'completed', onboarding_complete: true, database_configured: true, installation_id: 'example' }
        : name === 'info' ? { version: '2.0.0', object_storage: true, installation_id: 'example', installation_label: 'Beispiel', epoch_id: 'example-epoch', server_time: now }
        : name === 'capabilities' ? capabilities
        : name === 'registry/active' ? active
        : name === 'registry/active/export' ? config
        : name === 'registry/revisions' ? [active]
        : name === 'registry/drafts' || name === 'catalogs' ? []
        : name.endsWith('/identity/names') ? { names: ['Fenster in der Wohnung'] }
        : name.endsWith('/identity/preview') ? { preview_id: 'example', old: 'Fenster', new: body?.identifier, users: ['Heizung'], keeps_projection: false }
        : name.endsWith('/identity') ? { identifier: 'Fenster' }
        : name.startsWith('registry/objects/') && name.endsWith('/preview') ? objectPreview(decodeURIComponent(name.split('/').at(-2)!), body, config)
        : name.startsWith('registry/objects/') ? { row_version: 1, payload: [...config.contracts, ...config.sources].find(row => row.contract_id === id || row.source_id === id) ?? null }
        : name === 'editorial' ? { items: config.contracts.map(row => { const room = ROOMS[row.contract_id as string]; return { object: { kind: 'contract', id: row.contract_id }, editorial_version: 1, category: CATEGORY(row.contract_id as string), room: room ? { mode: 'ha', area_id: room[0], name: room[1], icon: 'mdi:home', missing: false } : { mode: 'none', area_id: null, name: '', icon: 'mdi:home', missing: false } }; }), draft_items: [] }
        : name === 'ha/entities' ? { items: config.bindings.map(row => { const entity_id = (row.adapter as Json).ha_entity_id as string; const place = /Küche|Schlafzimmer|Bad/.exec(row.display_name as string)?.[0]; return { entity_id, display_name: row.display_name, area_id: place ?? null, area_name: place ?? null, current_value: 'unknown' }; }), areas: [], next_cursor: null }
        : name === 'history/changes' ? changesFrom((scenario.history ?? history()) as HistoryItem[], GAPS as HistoryItem[], url.searchParams.get('contract_id')!, Date.parse(url.searchParams.get('since')!), Date.parse(url.searchParams.get('until')!), reference => reference === 'report-kitchen' ? CAUSE : null)
        : name === 'history/events' ? await eventsOf(scenario, url)
        : name === 'history/storage' ? { database_bytes: 1.23e10, tables: [], care: { available: true, limits: LIMITS } }
        : name === 'registry/adopted' ? { collections: {}, catalogs: {}, versions: [] }
        : name === 'history/query/contracts' ? { items: filtered(scenario.history ?? history(), url), next_cursor: null }
        : name.startsWith('history/query/gaps') ? { items: filtered(GAPS, url), next_cursor: null }
        : name.startsWith('history/query/') ? { items: [], next_cursor: null }
        : name === 'diagnostics/problems' ? { problems: [] }
        : name.startsWith('diagnostics/contracts/') ? { registry_revision: 12, input_epoch_id: 'example-epoch', inputs: inputsOf(id, config, contracts) }
        : name === 'sources/calendar-status' ? CALENDARS
        : name === 'sources/current' ? currentSources()
        : name === 'evidence/reference/report-kitchen' ? { source_id: 'sensor.window.kitchen' }
        : name.startsWith('evidence/') ? []
        : name === 'day-phase/plan' ? (body?.kind === 'year' ? yearPlan(Number(body.year), body.parameters as Record<string, number>) : dayPlan(String(body?.date ?? berlin(Date.parse(now)).slice(0, 10)), body?.parameters as Record<string, number>))
        : {};
    }
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(data) });
  });
  let dropped = false;
  await page.routeWebSocket('**/api/v1/ws', socket => {
    if (scenario.connected === false || dropped) { void socket.close(); return; }
    socket.onMessage(message => {
      const value = JSON.parse(String(message)) as Json;
      if (value.type === 'hello') socket.send(JSON.stringify({ type: 'welcome', installation_id: 'example' }));
      if (value.type === 'subscribe') {
        socket.send(JSON.stringify({ type: 'service_state', ready: true, publication_confirmed: true, persistence: 'ready', ha: 'connected', bridge: 'connected', mqtt: 'connected', reasons: [], conditions: [], ...scenario.service }));
        socket.send(JSON.stringify({ type: 'snapshot', epoch_id: 'example-epoch', publication_seq: 70, registry_revision: 12, contracts }));
        if (scenario.dropped) { dropped = true; setTimeout(() => void socket.close(), 300); }
      }
    });
  });
  return { config, contracts };
}

/** The newest report of every source that has one; the calendar answers through its own status. */
export function currentSources() {
  const at = (minute: string) => `2027-12-21T08:${minute}:00+01:00`;
  return Object.entries({ 'sensor.window.kitchen': 'open', 'sensor.window.bedroom': 'closed', 'sensor.window.bath': 'closed', 'sensor.door.flat': 'closed', 'sensor.bath.temperature': 21.3, 'phone.mika': 'home' })
    .map(([source_id, value]) => ({ source_id, value, forecast_points: 0, availability: 'available', problem: null, received_at: at('22'), measured_at: at('22'), valid_until: at('37') }));
}

function inputsOf(id: string, config: ReturnType<typeof household>, live: Record<string, Json>) {
  const raw: Record<string, unknown> = { 'sensor.window.kitchen': 'open', 'sensor.window.bedroom': 'closed', 'sensor.window.bath': 'closed', 'sensor.door.flat': 'closed', 'sensor.bath.temperature': 21.3, 'phone.mika': 'home' };
  const row = config.contracts.find(item => item.contract_id === id);
  return Object.fromEntries(((row?.inputs ?? []) as { name: string; ref: string }[]).map(({ name, ref }) => { const parent = config.contracts.find(item => ref.startsWith(`${item.contract_id}.`)); const value = parent ? (live[parent.contract_id as string]!.fields as Json)[ref.slice(String(parent.contract_id).length + 1)] : ref === 'calendar.main' ? field(null, gone('calendar_coverage_missing', ref)) : field(raw[ref]); return [name, value]; }));
}
const CALENDARS = [{ binding_id: 'calendar.main.binding', source_id: 'calendar.main', fetched_at: '2027-12-20T21:10:00+01:00', expires_at: '2027-12-20T22:10:00+01:00', error_code: 'fetch_failed', coverage: { covered: false, message: null, gap: null } }];
const GAPS = [{ id: 'gap-1', at: '2027-12-21T06:04:00+01:00', reason: 'history_gap' }];
/** Published answers of the last hours; the newest one equals the live value. */
export function history(): Json[] {
  let sequence = 0;
  const row = (id: string, type: string, version: number, at: string, fields: Record<string, ReturnType<typeof field>>) => ({ ...envelope(id, type, version, fields), id: `row-${++sequence}`, publication_seq: sequence, published_at: at, computed_at: at });
  const flat = (at: string, open: boolean, seconds = false) => row('opening.flat', 'opening_zone.facts', 1, at, { any_open: { ...field(open, { since: at }), evidence: (open ? ['report-kitchen'] : []) as never[] }, any_tilted: field(false), unclear: field(seconds), any_held: field(false), all_closed: field(!open) });
  const wake = (at: string, value: string, next: string | null) => row('sleep.mika.state', 'sleep.state_view', 2, at, { value: field(value, { since: at }), wake_next_wake_start: next ? field(next) : field(null, gone('calendar_coverage_missing', 'calendar.main')), since_at: field(at) });
  return [
    flat('2027-12-20T07:00:00+01:00', false), flat('2027-12-20T17:20:00+01:00', true), flat('2027-12-20T17:42:00+01:00', false), flat('2027-12-21T06:12:00+01:00', false), flat('2027-12-21T07:15:00+01:00', true), flat('2027-12-21T07:30:00+01:00', false), flat('2027-12-21T08:02:00+01:00', true),
    wake('2027-12-20T07:05:00+01:00', 'awake', '2027-12-21T07:00:00+01:00'), wake('2027-12-20T22:00:00+01:00', 'pre_sleep', '2027-12-21T07:00:00+01:00'), wake('2027-12-21T00:14:00+01:00', 'sleep', '2027-12-21T07:00:00+01:00'), wake('2027-12-21T07:00:00+01:00', 'waking', null), wake('2027-12-21T07:10:00+01:00', 'awake', null),
    row('opening.kitchen', 'opening.single_contact', 1, '2027-12-21T07:30:00+01:00', { value: field('closed') }), row('opening.kitchen', 'opening.single_contact', 1, '2027-12-21T08:02:00+01:00', { value: field('open') }),
    row('presence.household', 'presence.household_occupied', 1, '2027-12-20T07:40:00+01:00', { value: field(false) }), row('presence.household', 'presence.household_occupied', 1, '2027-12-20T17:18:00+01:00', { value: field(true) }), row('presence.household', 'presence.household_occupied', 1, '2027-12-21T06:48:00+01:00', { value: field(true) }),
    ...PHASES.length ? [row('day.phase', 'day.phase', 2, '2027-12-21T07:31:00+01:00', { value: field('late_morning', { since: '2027-12-21T07:31:00+01:00' }), main: field('morning') })] : [],
  ];
}
const CAUSE: Cause = { kind: 'source', source_id: 'sensor.window.kitchen' } ;
export const LIMITS = { publication: { days: null, suggested: 365 }, command_log: { days: null, suggested: 365 }, deadline: { days: null, suggested: 90 }, diagnostic_event: { days: 90, suggested: 90 } };
/** What the server says about a time: every change in it, and the last answer before it. */
async function eventsOf(scenario: Scenario, url: URL) {
  const since = Date.parse(url.searchParams.get('since')!); const until = Date.parse(url.searchParams.get('until')!);
  const stored = await scenario.api?.('history/query/observations', null, url) as { items?: Json[] } | undefined;
  const split = (rows: Json[], owner: string, time: string) => {
    const at = (row: Json) => Date.parse(String(row[time])); const sorted = [...rows].sort((a, b) => at(b) - at(a)); const early = sorted.filter(row => at(row) < since);
    return { inside: sorted.filter(row => at(row) >= since && at(row) <= until), edge: early.filter((row, index) => early.findIndex(other => other[owner] === row[owner]) === index) };
  };
  const contracts = split(scenario.history ?? history(), 'contract_id', 'published_at'); const sources = split(stored?.items ?? [], 'source_id', 'received_at');
  return { since: new Date(since).toISOString(), until: new Date(until).toISOString(), contracts: contracts.inside, sources: sources.inside, edge: { contracts: contracts.edge, sources: sources.edge }, earlier: contracts.edge.length > 0 };
}
function filtered(rows: Json[], url: URL) {
  const id = url.searchParams.get('contract_id'); const since = Date.parse(url.searchParams.get('since') ?? ''); const until = Date.parse(url.searchParams.get('until') ?? ''); const limit = Number(url.searchParams.get('limit') ?? 50);
  return rows.filter(row => { const at = Date.parse(String(row.published_at ?? row.at)); return (!id || !row.contract_id || row.contract_id === id) && !(at < since) && !(at > until); }).sort((a, b) => Date.parse(String(b.published_at ?? b.at)) - Date.parse(String(a.published_at ?? a.at))).slice(0, limit);
}

/** What the server answers to "Prüfen": the changed fields and who reads them. */
function objectPreview(id: string, body: Json | null, config: ReturnType<typeof household>): Json {
  const payload = (body?.payload ?? null) as Json | null; const before = [...config.contracts, ...config.sources].find(row => row.contract_id === id || row.source_id === id) ?? {};
  const fields = [...new Set([...Object.keys(before), ...Object.keys(payload ?? {})])].filter(field => payload && JSON.stringify(before[field]) !== JSON.stringify(payload[field]));
  const affected = config.contracts.filter(row => (row.inputs as { ref: string }[]).some(input => input.ref.startsWith(`${id}.`))).map(row => row.contract_id);
  return { preview_id: 'example', operation: payload ? 'update' : 'delete', row_version: 1, changed_fields: fields, field_changes: fields.map(field => ({ field, before: before[field] ?? null, after: payload![field] ?? null })), affected_contracts: affected, affected_count: affected.length, findings: [], object_id: id };
}
