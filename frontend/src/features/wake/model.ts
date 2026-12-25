import { readableName } from '@/features/ask/shipped';
import { contractTitle } from '@/features/contracts/presentation';
import { flowContract, flowOf, wakePlanOf, wakeSettings } from '@/features/contracts/detail/sleep';
import type { Detail } from '@/features/contracts/detail/useDetail';
import { typeKey, type TypeEntry } from '@/features/authoring/catalog';
import { asArray, asObject, str } from '@/features/authoring/model';
import { patchObject } from '@/features/authoring/ObjectActions';
import { resolveRef } from '@/features/authoring/usage';
import { hasTranslation, t } from '@/i18n';
import { isObject, type JsonObject } from '@/lib/json';
import type { FieldValue, Registry } from '@/lib/types';
import { whenText } from '@/lib/when';

/** The sleep flow behind a wake plan and everything the pages need from it. */
export interface Wake { id: string; contract: JsonObject; entry?: TypeEntry; settings: JsonObject; inputs: string[] }
export function wakeOf(detail: Detail): Wake | null {
  const contract = flowContract(detail.id, detail.config); if (!contract) return null;
  const entry = detail.types.find(item => item.key === typeKey(str(contract.type_id), Number(contract.type_version)));
  return { id: str(contract.contract_id), contract, entry, settings: wakeSettings(contract) ?? {}, inputs: entry?.inputs.map(input => input.name) ?? [] };
}
export const withSettings = (base: Registry, wake: Wake, change: JsonObject): Registry =>
  patchObject(base, 'contracts', 'contract_id', wake.id, { parameters: { ...asObject(wake.contract.parameters), wake_settings: { ...wake.settings, ...change } } });
export const profileOf = (settings: JsonObject, id: 'weekday' | 'weekend') => asObject(asObject(settings.profiles)[id]);

/** One rule in the order in which the server asks them. */
export interface RuleRow { id: string; name: string; skip: boolean; time: string; enabled: boolean; own: boolean; saturday: boolean }
const ownRules = (settings: JsonObject) => asArray(settings.rules).filter(isObject);
/** Newer flows ask the rules as listed; older ones by their number, together with the two profiles. */
export const listOrder = (wake: Wake) => wake.inputs.includes('wake_limits') || ownRules(wake.settings).some(rule => asArray(rule.day_kinds).length > 0);
export function orderedRules(wake: Wake): RuleRow[] {
  const { settings } = wake;
  const own = ownRules(settings).map(rule => ({ rank: Number(rule.priority ?? 100), row: { id: str(rule.id), name: str(rule.name) || str(rule.id), skip: rule.action === 'skip', time: str(rule.wake_time), enabled: rule.enabled !== false, own: true, saturday: asArray(rule.weekdays).includes(5) } }));
  const profiles = (['weekday', 'weekend'] as const).map(id => ({ rank: id === 'weekday' ? 100 : 110, row: { id: `profile_${id}`, name: str(profileOf(settings, id).label) || id, skip: false, time: str(profileOf(settings, id).wake_time), enabled: true, own: false, saturday: id === 'weekend' } }));
  const all = [...own, ...profiles];
  if (!listOrder(wake)) all.sort((a, b) => a.rank - b.rank || compare(a.row.name, b.row.name) || compare(a.row.id, b.row.id));
  return all.map(item => item.row);
}
const compare = (a: string, b: string) => a < b ? -1 : a > b ? 1 : 0;
export const ruleEffect = (rule: RuleRow) => rule.skip ? t('ux.wake.rule.skip') : t('ux.wake.rule.at', { time: rule.time });

/** What counts on which day, as the page lists it: absence always first, the two standard days last. */
export function ruleLines(wake: Wake): { title: string; sub: string }[] {
  const rows = orderedRules(wake).filter(rule => rule.enabled); const free = rows.find(rule => rule.saturday && !rule.skip && rule.time);
  const lines = rows.flatMap(rule => rule.own ? [{ title: rule.name, sub: ruleEffect(rule) }]
    : rule.id === 'profile_weekday' ? [{ title: t('ux.wake.rule.workday'), sub: ruleEffect(rule) }]
      : [{ title: t('ux.wake.rule.vacation'), sub: t('ux.wake.rule.free', { time: free?.time ?? rule.time }) }, { title: t('ux.wake.rule.weekend'), sub: t('ux.wake.rule.free', { time: rule.time }) }]);
  // The two standard days never apply to the same day, so the usual one may stand last.
  const workday = lines.findIndex(line => line.title === t('ux.wake.rule.workday')); if (listOrder(wake) && workday >= 0) lines.push(...lines.splice(workday, 1));
  return [{ title: t('ux.wake.rule.absent'), sub: t('ux.wake.rule.absent.sub') }, ...lines].map((line, index) => ({ ...line, title: t('ux.diff.within', { outer: String(index + 1), inner: line.title }) }));
}

/** The rules in a new order, or null when numbers alone cannot express it. */
export function reorder(wake: Wake, ids: string[]): JsonObject[] | null {
  const rules = ownRules(wake.settings); const next = ids.map(id => rules.find(rule => rule.id === id)!);
  if (listOrder(wake)) return next;
  const ranks = rules.map(rule => Number(rule.priority ?? 100)).sort((a, b) => a - b);
  const changed = next.map((rule, index) => ({ ...rule, priority: ranks[index]! }));
  const result = orderedRules({ ...wake, settings: { ...wake.settings, rules: changed } }).filter(rule => rule.own).map(rule => rule.id);
  return result.every((id, index) => id === ids[index]) ? changed : null;
}

const usable = (field: FieldValue | undefined) => !!field && ['valid', 'held'].includes(field.status) && field.value !== null && field.value !== undefined;
/** The planned waking as the server published it, from whichever contract carries it. */
export function planned(detail: Detail) {
  const plan = wakePlanOf(detail); const flow = flowOf(detail);
  const envelope = [plan?.id, detail.id, flow].map(id => id ? detail.live?.[id] : undefined).find(item => item && ('next_wake_start' in item.fields || 'wake_next_wake_start' in item.fields));
  const field = (name: string): FieldValue | undefined => envelope?.fields[name] ?? envelope?.fields[`wake_${name}`];
  const next = field('next_wake_start'); const decision = str(field('decision')?.value).split(';')[0]!;
  const reasons = [next, decision ? undefined : field('decision')].flatMap(item => item?.reasons ?? []);
  const why = decision && hasTranslation(`codes.wake.${decision}`) ? t(`codes.wake.${decision}`) : '';
  const floor = envelope?.fields.wake_floor_at; const source = str(envelope?.fields.wake_floor_source?.value);
  return {
    plan, next: usable(next) ? str(next!.value) : null, unknown: !next || next.status === 'unknown' || next.status === 'unresolved', decision, reasons, date: str(field('plan_date')?.value),
    title: usable(next) ? t('ux.wake.next', { when: whenText(str(next!.value), detail.now) }) : next?.status === 'not_applicable' ? t('ux.wake.none') : t('ux.wake.unknown'), why,
    /** Only a floor the server confirmed, together with its reason. */
    floor: usable(floor) && ['sun2', 'astronomy', 'fallback'].includes(source) ? { at: str(floor!.value), source } : null,
  };
}

/** The two (or three) signs of being awake that a plan can use. */
export interface Signal { key: 'hot_water' | 'floor_door' | 'nintendo'; flag: string; ref: string; name: string; on: boolean }
export const SIGNALS = ['hot_water', 'floor_door', 'nintendo'] as const;
export const fits = (key: string, contract: JsonObject) => contract.enabled !== false && (key === 'hot_water' ? contract.type_id === 'climate.shower_active' : key === 'floor_door' && str(contract.type_id).startsWith('opening.'));
/** Contract behind a link; files name the contract, stored links may name one of its values. */
export const targetOf = (ref: string, config: Registry) => { const target = resolveRef(ref, config); return target?.kind === 'contract' ? target.id : ''; };
export function signalsOf(wake: Wake, config: Registry): Signal[] {
  return SIGNALS.filter(key => key !== 'nintendo' || wake.inputs.includes(key) && asArray(wake.contract.inputs).filter(isObject).some(input => input.name === key)).map(key => {
    const ref = str(asArray(wake.contract.inputs).filter(isObject).find(input => input.name === key)?.ref); const id = targetOf(ref, config);
    const name = contractTitle(asArray(config.contracts).filter(isObject).find(row => row.contract_id === id)) || readableName(str(asArray(config.sources).filter(isObject).find(row => row.source_id === ref)?.display_name)) || id || ref;
    return { key, flag: `${key}_enabled`, ref, name, on: wake.settings[`${key}_enabled`] === true };
  });
}
/** Reads the small file with the two signals; null when it does not belong to this household. */
export function readSignals(text: string, config: Registry): Record<'hot_water' | 'floor_door', string> | null {
  try {
    const data = asObject(JSON.parse(text)); if (data.format !== 'prisma.sleep.sources.v1') return null;
    const contracts = asArray(config.contracts).filter(isObject); const pick = (key: 'hot_water' | 'floor_door') => { const ref = data[key]; return typeof ref === 'string' && contracts.some(row => row.contract_id === ref && fits(key, row)) ? ref : null; };
    const hot_water = pick('hot_water'); const floor_door = pick('floor_door');
    return hot_water && floor_door ? { hot_water, floor_door } : null;
  } catch { return null; }
}

/** The manual source that holds the exception for one day. */
export function exceptionSource(wake: Wake, config: Registry): string | null {
  const ref = str(asArray(wake.contract.inputs).filter(isObject).find(input => input.name === 'manual_exception')?.ref);
  const source = asArray(config.sources).filter(isObject).find(row => row.source_id === ref);
  return source?.origin === 'manual' && source.manual_structured_schema === 'wake_exception_v1' ? ref : null;
}
