import { AlarmClock, Bath, Battery, BriefcaseBusiness, CalendarDays, CircleHelp, Clapperboard, CloudSun, Cog, DoorClosed, Droplets, House, Lightbulb, MapPin, MonitorSmartphone, Moon, Phone, Shapes, Sun, Thermometer, Wind, Grid2X2, type LucideIcon } from 'lucide-react';
import { hasTranslation, t } from '@/i18n';
import { asArray, asObject, str, type FieldSchema } from '@/features/authoring/model';
import { resolveRef } from '@/features/authoring/usage';
import type { Category } from '@/features/editorial/model';
import { phaseName } from '@/features/dayphase/names';
import { clockOf, daysAgo, whenText, wholeMinute } from '@/lib/when';
import { isObject, type JsonObject } from '@/lib/json';
import type { Envelope, FieldValue, Registry } from '@/lib/types';
import { contractTitle, contractFieldValue, contractTypeId } from '@/features/contracts/presentation';
import { problemSources } from '@/features/overview/overviewModel';
import { restAnswer, type Rest } from '@/features/sources/pages/resting';
import { coreFields } from '@/features/contracts/outputPresentation';
import { mediaDetail, type Reports } from './media';
import { answerWord, isRawName, notApplicableText, shippedText } from './shipped';
import { openingNoun, placeInName, placePhrase, sentence, thingOf } from './words';

/**
 * A contract as a question with its answer (UX §5). A question exists only for
 * contract types whose meaning is fixed by their definition. Every other
 * contract keeps its readable name; nothing is guessed from an ID.
 */
export interface Asked {
  id: string;
  typeId: string;
  /** The readable contract name, always shown small next to a question. */
  name: string;
  question: string | null;
  title: string;
  answer: string;
  /** A second question the same contract answers: a window zone is asked about "open" and about "tilted". */
  also?: { question: string; answer: string; unsure: boolean };
  /** False when there is no usable answer right now. */
  known: boolean;
  /** False while the answer is that there is nothing to answer: the device is off, nothing plays. */
  applies: boolean;
  /** Something is missing. "Does not apply right now" is an ordinary answer, not a problem. */
  unsure: boolean;
  enabled: boolean;
  since: string | null;
  icon: LucideIcon;
  group: 'you' | 'home';
  category: Category;
  room: string;
  needsYou: boolean;
}
export interface AskContext {
  config: Registry | null | undefined;
  live: Record<string, Envelope> | null | undefined;
  now: number;
  /** The last report of every source, for answers that can name more than the contract itself. */
  reports?: Reports;
  /** Sources whose device is off or has nothing to do. */
  resting?: ReadonlyMap<string, Rest>;
  fields?: Record<string, FieldSchema>;
  category?: Category;
  room?: string;
}

const PLAIN: Record<string, string> = {
  'presence.household_occupied': 'household', 'sleep.state_view': 'awake', 'wake.plan_view': 'wake', 'day.phase': 'phase',
  'day.context': 'dayKind', 'climate.outdoor_temperature': 'outdoorTemperature', 'climate.outdoor_humidity': 'outdoorHumidity', 'climate.wind_speed': 'wind',
  'climate.shower_active': 'shower', 'communication.call_active': 'call', 'activity.homeoffice': 'homeoffice', 'outdoor.brightness': 'brightness',
  'outdoor.illuminance': 'brightness', 'season.meteorological': 'season', 'presence.place': 'place', 'presence.distance': 'distance', 'presence.approaching': 'approaching',
};
const IN_ROOM: Record<string, string> = { 'climate.room_temperature': 'temperature', 'climate.room_humidity': 'humidity', 'room.dark': 'dark' };
/** Kinds that exist once per thing: their question names the thing as soon as it has a name. */
const PER_ITEM = /^(device\.|connectivity\.|resource\.|light\.|activity\.work_light$|climate\.(thermostat|toilet_event)$|media\.(device_|playback_facts)|presence\.command_context$|ha\.manual_change$)/;
/** Contracts with several facts answer with this one. */
const ANSWER_FIELD: Record<string, string> = { 'media.privacy_facts': 'active', 'media.playback_facts': 'playing', 'climate.thermostat': 'temperature' };
const TYPE_ICONS: [RegExp, LucideIcon][] = [[/^presence\.(household|location)/, House], [/^presence\./, MapPin], [/^(sleep\.|daily\.)/, Sun], [/^wake\./, AlarmClock], [/^day\.phase/, Sun], [/^day\./, CalendarDays], [/^opening_zone/, Grid2X2], [/temperature|dew_point/, Thermometer], [/humidity/, Droplets], [/^climate\.(shower|toilet)/, Bath], [/wind/, Wind], [/^(outdoor|sun|season)\./, CloudSun], [/^communication\./, Phone], [/^activity\./, BriefcaseBusiness], [/^device\.(battery|charging)/, Battery], [/^media\.|^device\.(appletv|console|media)/, Clapperboard], [/^device\.|^connectivity\./, MonitorSmartphone], [/^light\.|resource\.light|room\.dark/, Lightbulb]];
const CATEGORY_ICONS: Record<Category, LucideIcon> = { climate: Thermometer, light_cover: Lightbulb, presence: House, sleep_wake: Moon, media: Clapperboard, other: Shapes, openings: Grid2X2, time: Sun, devices: MonitorSmartphone, system: Cog };

/** The class of a title says how to treat it; the title itself is the answer. */
const CLASS_AFTER = /^media\.(homepods|ps5|pc)_class$/;

export const usable = (field: FieldValue | undefined): field is FieldValue => !!field && (field.status === 'valid' || field.status === 'held') && field.value !== null && field.value !== undefined;
const text = (key: string, values?: Record<string, string | number>) => t(`ux.ask.${key}`, values);

/** Members of a zone that are open right now, by the contracts it reads. */
export function openMembers(contract: JsonObject, context: Pick<AskContext, 'config' | 'live'>) {
  const contracts = asArray(context.config?.contracts).filter(isObject);
  return asArray(contract.inputs).filter(isObject).flatMap(input => {
    const target = resolveRef(str(input.ref), context.config);
    if (target?.kind !== 'contract') return [];
    const member = contracts.find(item => item.contract_id === target.id);
    const field = context.live?.[target.id]?.fields.value;
    return member ? [{ id: target.id, name: contractTitle(member, target.id), field, value: usable(field) ? str(field.value) : null }] : [];
  });
}

const zoneOf = (name: string): 'window' | 'door' | 'any' => /fenster/i.test(name) && !/tür/i.test(name) ? 'window' : /tür/i.test(name) && !/fenster/i.test(name) ? 'door' : 'any';

/** "Is a window open?" and "Is one tilted?" each get their own answer (#365 point 12). */
function zoneAnswer(kind: 'open' | 'tilted', contract: JsonObject, envelope: Envelope, context: AskContext): string | null {
  const field = envelope.fields[`any_${kind}`];
  if (field?.value === true) {
    const members = openMembers(contract, context).filter(item => item.value === kind);
    if (members.length > 1) return text(`zone.${kind}Many`, { count: members.length });
    const place = members[0] && placeInName(members[0].name);
    return place ? text(`zone.${kind}At`, { place }) : text(`zone.${kind}`);
  }
  if (envelope.fields.unclear?.value === true) return text('zone.unclear');
  return usable(field) ? text('zone.none') : null;
}

export function questionOf(contract: JsonObject, context: Pick<AskContext, 'config' | 'room'>): string | null {
  const typeId = str(contract.type_id); const name = contractTitle(contract, str(contract.contract_id));
  if (PLAIN[typeId]) return text(`${PLAIN[typeId]}.q`);
  if (IN_ROOM[typeId]) {
    const place = placeInName(name) ?? (context.room ? placePhrase(context.room) : null);
    return place ? text(`${IN_ROOM[typeId]}.q`, { place }) : context.room ? text(`${IN_ROOM[typeId]}.named`, { name: context.room }) : text(`${IN_ROOM[typeId]}.named`, { name });
  }
  if (typeId === 'opening_zone.facts') return text(`zone.${zoneOf(name)}`);
  if (typeId === 'opening.single_contact' || typeId === 'opening.dual_contact') {
    const noun = openingNoun(name);
    return noun ? text(noun.kind === 'window' ? 'opening.open' : 'opening.closed', { the: noun.the }) : text('opening.named', { name });
  }
  if (typeId === 'presence.location') {
    const places = asArray(context.config?.contracts).filter(isObject).filter(item => item.type_id === 'presence.location' && item.enabled !== false);
    return places.length <= 1 ? text('location.q') : text('location.named', { name });
  }
  const single = shippedText(typeId, 'q');
  if (!single) return null;
  const own = !isRawName(typeId, str(contract.display_name));
  const several = asArray(context.config?.contracts).filter(isObject).filter(item => item.type_id === typeId && item.enabled !== false).length > 1;
  if (!several && !(own && PER_ITEM.test(typeId))) return single;
  if (!PER_ITEM.test(typeId)) return shippedText(typeId, 'named', { name });
  const thing = thingOf(name); const the = thing.the ?? thing.name;
  return thing.many && shippedText(typeId, 'many', { the }) || thing.the && shippedText(typeId, 'the', { the }) || shippedText(typeId, 'named', { name: thing.name });
}

/** The question a template answers, before a contract gives it a room or a name. */
export function questionOfType(typeId: string): string | null {
  const key = PLAIN[typeId] ? `ux.ask.${PLAIN[typeId]}.q` : `ux.ask.type.${typeId}`;
  return hasTranslation(key) ? t(key) : shippedText(typeId, 'q');
}

/** The answer in everyday words. `null` means that no contract-specific wording exists. */
function knownAnswer(contract: JsonObject, envelope: Envelope, context: AskContext): string | null {
  const typeId = str(contract.type_id); const fields = envelope.fields; const value = answerField(typeId, envelope)?.value; const yes = (flag: unknown) => text(flag ? 'yes' : 'no');
  if (typeId === 'opening_zone.facts') return zoneAnswer('open', contract, envelope, context);
  if (typeId.startsWith('opening.')) {
    const door = openingNoun(contractTitle(contract, '')); const state = str(value);
    if (!hasTranslation(`ux.ask.opening.state.${state}`)) return null;
    if (!door) return text(`opening.state.${state}`);
    return door.kind === 'window' ? text(state === 'closed' ? 'no' : state === 'tilted' ? 'opening.yesTilted' : 'yes') : text(state === 'closed' ? 'yes' : state === 'tilted' ? 'opening.noTilted' : 'opening.noOpen');
  }
  if (typeId === 'sleep.state_view') {
    const key = `ux.ask.awake.${str(value)}`; if (!hasTranslation(key)) return null;
    const since = str(fields.since_at?.value) || fields.value?.since_at;
    return value === 'awake' && since && daysAgo(since, context.now) === 0 ? text('awake.since', { time: clockOf(since) }) : t(key);
  }
  if (typeId === 'wake.plan_view') {
    const next = fields.next_wake_start;
    if (usable(next)) return sentence(whenText(str(next.value), context.now));
    return fields.status?.value === 'skipped' || fields.status?.value === 'inactive' || fields.status?.value === 'holiday' ? text('wake.none') : null;
  }
  if (typeId === 'day.phase') return phaseName(str(value));
  const word = answerWord(typeId, value);
  if (typeId === 'media.quiet_facts') {
    const reasons = ['entry_door_open', 'track_muted'].filter(name => fields[name]?.value === true);
    return reasons.length ? text(`quiet.${reasons.length > 1 ? 'both' : reasons[0]!}`) : yes(false);
  }
  if (typeId.startsWith('media.')) {
    const detail = mediaDetail(contract, envelope, context); const flag = answerField(typeId, envelope)?.value;
    if (typeId === 'media.playback_facts') return detail ?? text(flag ? 'somethingPlays' : 'nothingPlays');
    if (typeId === 'media.stash_slot' && fields.active?.value === false) return text('nothingPlays');
    // What plays comes first; how Prisma classes it is only an addition. A question for yes or no gets its yes or no first.
    if (detail) return typeId === 'media.device_state' ? detail : typeId === 'media.stash_slot' ? value === 'private' ? text('detail', { answer: detail, more: text('private') }) : detail
      : text('detail', CLASS_AFTER.test(typeId) && word ? { answer: detail, more: word } : { answer: word ?? (typeof flag === 'boolean' ? yes(flag) : sentence(String(flag))), more: detail });
  }
  if (word) return word;
  if (typeof value === 'boolean') return PLAIN[typeId] || IN_ROOM[typeId] || questionOfType(typeId) ? yes(value) : null;
  return null;
}

/** The field that carries the answer of this contract type. */
export function answerField(typeId: string, envelope: Envelope | null | undefined): FieldValue | undefined {
  const fields = envelope?.fields; if (!fields) return undefined;
  if (typeId === 'opening_zone.facts') return ['any_open', 'unclear'].map(name => fields[name]).find(field => field?.value === true) ?? fields.any_open;
  if (typeId === 'media.quiet_facts') {
    const both = [fields.entry_door_open, fields.track_muted].filter(field => !!field && field.status !== 'not_applicable') as FieldValue[];
    // One reason is enough for a yes; a no needs both.
    return both.find(field => usable(field) && field.value === true) ?? both.find(field => !usable(field)) ?? both.sort((a, b) => Date.parse(b.since_at ?? '') - Date.parse(a.since_at ?? '') || 0)[0] ?? fields.entry_door_open;
  }
  const own = ANSWER_FIELD[typeId]; if (own && fields[own]) return fields[own];
  if (typeId === 'wake.plan_view') return usable(fields.next_wake_start) ? fields.next_wake_start : fields.status ?? fields.next_wake_start;
  return fields[coreFields(typeId, Object.keys(fields))[0] ?? 'value'];
}

/** The name of the field that carries the answer, also before a value exists. */
export const answerName = (typeId: string, names: string[]): string => typeId === 'opening_zone.facts' ? 'any_open' : typeId === 'media.quiet_facts' ? 'entry_door_open' : typeId === 'wake.plan_view' ? 'next_wake_start' : names.find(name => name === ANSWER_FIELD[typeId]) ?? coreFields(typeId, names)[0] ?? 'value';

/** The answer is missing only because its devices are off or have nothing to do. */
export function restOfContract(id: string, envelope: Envelope, context: Pick<AskContext, 'config' | 'resting'>): Rest | null {
  if (!context.resting?.size) return null;
  const roots = problemSources(Object.values(envelope.fields).flatMap(field => field.reasons), context.config, id);
  const rests = roots.map(root => context.resting!.get(root));
  return rests.length && rests.every(Boolean) ? rests.includes('off') ? 'off' : rests.includes('idle') ? 'idle' : 'colour' : null;
}

export function askContract(contract: JsonObject, context: AskContext): Asked {
  const id = str(contract.contract_id); const typeId = str(contract.type_id); const name = contractTitle(contract, id); const enabled = contract.enabled !== false;
  const envelope = context.live?.[id] ?? null; const field = answerField(typeId, envelope); const category = context.category ?? 'other';
  const question = questionOf(contract, context);
  const noun = openingNoun(name);
  const icon = typeId.startsWith('opening.') ? noun?.kind === 'window' ? Grid2X2 : DoorClosed : TYPE_ICONS.find(([pattern]) => pattern.test(typeId))?.[1] ?? CATEGORY_ICONS[category] ?? CircleHelp;
  const known = enabled && usable(field); const rest = enabled && !known && envelope && field?.status !== 'not_applicable' ? restOfContract(id, envelope, context) : null;
  const applies = !enabled || !rest && field?.status !== 'not_applicable';
  const fieldName = Object.entries(envelope?.fields ?? {}).find(([, item]) => item === field)?.[0] ?? 'value';
  let answer: string;
  if (!enabled) answer = t('ux.ask.off');
  else if (!envelope || !field) answer = t('ux.ask.unknown');
  else if (field.status === 'not_applicable') answer = notApplicableText(typeId, context.fields?.[fieldName]);
  else if (rest) answer = restAnswer(rest);
  else if (!known) answer = t('ux.ask.unknown');
  else answer = knownAnswer(contract, envelope, context) ?? sentence(contractFieldValue(contractTypeId(envelope), fieldName, field, context.fields?.[fieldName]));
  // Doors rarely tilt: a door zone asks only once one of them is tilted.
  const tilts = typeId === 'opening_zone.facts' && enabled && !rest && envelope && (zoneOf(name) !== 'door' || envelope.fields.any_tilted?.value === true);
  const tilted = tilts ? zoneAnswer('tilted', contract, envelope, context) : null;
  const also = tilts ? { question: text(`zone.${zoneOf(name)}Tilted`), answer: tilted ?? t('ux.ask.unknown'), unsure: !tilted && context.live !== null } : undefined;
  return { id, typeId, name, question, title: question ?? name, answer, also, known, applies, unsure: enabled && !known && context.live !== null && applies, enabled, icon, category, room: context.room ?? '',
    since: known && field?.since_at ? typeId === 'day.phase' ? wholeMinute(field.since_at) : field.since_at : null, group: ['presence', 'sleep_wake', 'time'].includes(category) || /^(presence|sleep|wake|day)\./.test(typeId) ? 'you' : 'home',
    needsYou: enabled && envelope?.contract_health === 'degraded' && !rest };
}

const ORDER = ['presence.household_occupied', 'presence.location', 'sleep.state_view', 'wake.plan_view', 'day.phase', 'day.context_at', 'opening_zone.facts', 'opening.dual_contact', 'opening.single_contact', 'climate.room_temperature', 'climate.room_humidity'];
/** Everyday questions first, contracts without a fixed question last, names in between. */
export const askOrder = (a: Asked, b: Asked): number => {
  const rank = (item: Asked) => { const index = ORDER.indexOf(item.typeId); return index >= 0 ? index : item.question ? ORDER.length : ORDER.length + 1; };
  return rank(a) - rank(b) || a.title.localeCompare(b.title, 'de');
};

/** Parameters of the wake plan live in the internal sleep flow; it stays out of the lists of questions. */
export const isInternal = (contract: JsonObject) => contract.type_id === 'sleep.flow';
export const parametersOf = (contract: JsonObject | undefined) => asObject(contract?.parameters);
