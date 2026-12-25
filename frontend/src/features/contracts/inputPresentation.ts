import { hasTranslation, t } from '@/i18n';
import { isCalendarCache } from '@/components/CalendarReading';
import { answerWord } from '@/features/ask/shipped';
import { asArray, asObject, str, type FieldSchema } from '@/features/authoring/model';
import { isObject, type JsonObject } from '@/lib/json';
import type { Envelope, FieldValue, Registry } from '@/lib/types';
import { contractFieldValue, contractSources, type ContractSource } from './presentation';
import { resolveRef } from '@/features/authoring/usage';

export function contractDefinition(envelope: Envelope, config: Registry | null): JsonObject {
  const type = envelope.type.id ?? envelope.type.type_id;
  const version = envelope.type.version ?? envelope.type.type_version;
  return asArray(config?.definitions).filter(isObject).find(definition => definition.type_id === type && definition.type_version === version) ?? {};
}
export function inputSchema(name: string, envelope: Envelope, config: Registry | null): FieldSchema | undefined {
  const declared = asArray(contractDefinition(envelope, config).inputs).filter(isObject).find(input => input.name === name)?.schema;
  const contract = asArray(config?.contracts).filter(isObject).find(item => item.contract_id === envelope.contract_id);
  const ref = str(asArray(contract?.inputs).filter(isObject).find(input => input.name === name)?.ref);
  const target = resolveRef(ref, config);
  const reported = target?.kind === 'source' ? asArray(config?.sources).filter(isObject).find(item => item.source_id === target.id)?.value_schema as FieldSchema | undefined : undefined;
  // A template need not name a unit; then the number is shown in the one its source reports.
  return isObject(declared) ? { ...declared as FieldSchema, unit: str(declared.unit) || reported?.unit || null } : reported;
}
/** What an input reported, in the words of the contract or source it comes from. No key, no code, no whole calendar. */
export function inputText(input: Pick<ContractSource, 'kind' | 'id' | 'ref' | 'inputName'>, field: FieldValue, envelope: Envelope | null, config: Registry | null): string {
  const schema = envelope ? inputSchema(input.inputName, envelope, config) : undefined; const value = field.value;
  if (!known(field) || value === null || value === undefined) return contractFieldValue(undefined, input.inputName, field, schema);
  if (isCalendarCache(value)) { const count = (value.events as unknown[]).length; return t(count === 1 ? 'ux.value.eventOne' : count ? 'ux.value.events' : 'ux.value.noEvents', { count }); }
  if (typeof value === 'object') return t('ux.value.several');
  const source = asArray(config?.bindings).filter(isObject).find(item => item.source_id === input.id);
  const projection = str(asObject(asObject(source?.adapter).calendar).projection) || (/(?:^|\.)(minute_of_day|weekday)$/.exec(input.ref)?.[1] ?? input.inputName);
  if (typeof value === 'number' && value >= 0 && value < 1440 && (/^minute(_of_day)?$/.test(projection) || schema?.unit === 'minute_of_day'))
    return t('a2.read.clockTime', { time: `${String(Math.floor(value / 60)).padStart(2, '0')}:${String(Math.floor(value % 60)).padStart(2, '0')}` });
  // Monday is 1, as in ISO 8601; the first Monday of the calendar era names the days.
  if (typeof value === 'number' && projection === 'weekday' && Number.isInteger(value) && value >= 1 && value <= 7) return new Intl.DateTimeFormat('de-DE', { weekday: 'long', timeZone: 'UTC' }).format(Date.UTC(2024, 0, value));
  const target = input.kind === 'contract' ? resolveRef(input.ref, config) : null;
  if (target) {
    const type = str(asArray(config?.contracts).filter(isObject).find(item => item.contract_id === target.id)?.type_id); const name = target.field ?? 'value';
    if (type.startsWith('opening.') && name === 'value' && hasTranslation(`ux.ask.opening.state.${String(value)}`)) return t(`ux.ask.opening.state.${String(value)}`).toLocaleLowerCase('de');
    return (name === 'value' && answerWord(type, value)) || contractFieldValue(type, name, field, schema);
  }
  return contractFieldValue(undefined, input.inputName, field, schema);
}
const known = (field?: FieldValue) => field && ['valid', 'held'].includes(field.status);
function guard(rule: JsonObject, inputs: Record<string, FieldValue>): { matches: boolean; name: string } | null {
  if (rule.op === 'input' && known(inputs[str(rule.name)]) && typeof inputs[str(rule.name)]?.value === 'boolean') return { matches: inputs[str(rule.name)]!.value === true, name: str(rule.name) };
  if (rule.op === 'not') { const nested = guard(asObject(asArray(rule.args)[0]), inputs); return nested ? { ...nested, matches: !nested.matches } : null; }
  return null;
}
function isNotApplicable(rule: JsonObject): boolean {
  if (rule.op === 'not_applicable') return asObject(rule.arg).op === 'literal' && asObject(rule.arg).value === true;
  return ['map', 'unit_scale'].includes(str(rule.op)) && isNotApplicable(asObject(rule.arg));
}
/** Explains an already server-confirmed status using only an explicit, proven
 * input guard. Unsupported or ambiguous rules never create a guessed cause. */
export function notApplicableValue(envelope: Envelope, name: string, config: Registry | null, inputs: Record<string, FieldValue>, schema?: FieldSchema, names: Record<string, string> = {}): string {
  if (typeof schema?.not_applicable_text === 'string' && schema.not_applicable_text.trim()) return schema.not_applicable_text;
  let rule = asObject(asObject(contractDefinition(envelope, config).outputs)[name]);
  for (let depth = 0; depth < 16 && rule.op === 'map'; depth++) rule = asObject(rule.arg);
  let trigger = '';
  if (rule.op === 'not_applicable' && asObject(rule.arg).op === 'input') {
    const candidate = str(asObject(rule.arg).name);
    if (known(inputs[candidate]) && inputs[candidate]?.value === true) trigger = candidate;
  } else if (rule.op === 'first_match') {
    for (const branch of asArray(rule.cases).filter(isObject)) {
      const condition = guard(asObject(branch.when), inputs);
      if (!condition) break;
      if (!condition.matches) continue;
      if (isNotApplicable(asObject(branch.then))) trigger = condition.name;
      break;
    }
  }
  if (!trigger) {
    const references = envelope.fields[name]?.reasons?.map(reason => reason.input) ?? [];
    const candidates = Object.keys(inputs).filter(input => references.includes(input));
    if (candidates.length === 1) trigger = candidates[0]!;
  }
  if (!trigger || !inputs[trigger]) return t('b22.na.noProof');
  const input = contractSources(envelope.contract_id, config, []).find(item => item.inputName === trigger);
  return t('b22.na.input', { name: names[trigger] || input?.name || trigger, value: input ? inputText(input, inputs[trigger]!, envelope, config) : contractFieldValue(undefined, trigger, inputs[trigger]!, inputSchema(trigger, envelope, config)) });
}
