import { asArray, asObject, str } from '@/features/authoring/model';
import { hasTranslation, t } from '@/i18n';
import { isObject, type JsonObject } from '@/lib/json';
import type { CurrentSource } from './model';

/** Why a device does not name a detail right now: it is switched off, it is on and has nothing to do, or a lamp shows a colour. */
export type Rest = 'off' | 'idle' | 'colour';
const OFF = new Set(['off', 'standby', 'offline', 'rest_mode']);
const BUSY = new Set(['playing', 'paused', 'buffering', 'unavailable', 'unknown']);
const COLOUR_TEMPERATURE = /^color_temp(_kelvin|_mireds)?$/;

/**
 * Details of a device – volume, title, brightness – exist only while it is in use. Without them nothing is
 * broken as long as the device itself answers. Only the device's own state decides, never a guess from a name.
 */
export function restOf(adapter: JsonObject, report: CurrentSource | undefined, state: string | undefined): Rest | null {
  if (adapter.kind !== 'ha_attribute') return null;
  // A lamp that shows a colour reports no colour temperature. It answers, only this detail is empty (#365 point 22).
  if (/^light\./.test(str(adapter.ha_entity_id)) && COLOUR_TEMPERATURE.test(str(adapter.ha_attribute)) && report && report.value === null
    && (report.availability === 'available' || !!report.problem) && state !== 'unavailable' && state !== 'unknown') return state && OFF.has(state) ? 'off' : 'colour';
  if (report && report.availability !== 'available') return null;
  if (state && OFF.has(state)) return 'off';
  if (!/^media_player\./.test(str(adapter.ha_entity_id)) || state && BUSY.has(state)) return null;
  // A player that has reported before and does not say what it does: no title is an ordinary answer.
  return state || report ? 'idle' : null;
}

/** The state each device last reported itself, by its name in Home Assistant. */
export function deviceStates(bindings: JsonObject[], current: CurrentSource[] | undefined): Map<string, string> {
  const states = new Map<string, string>();
  for (const binding of bindings) {
    const adapter = asObject(binding.adapter); if (adapter.kind !== 'ha_state') continue;
    const report = current?.find(item => item.source_id === binding.source_id);
    if (!report) continue;
    const state = report.availability !== 'available' ? 'unavailable' : typeof report.value === 'boolean' ? report.value ? 'on' : 'off' : str(report.value as string);
    if (state) states.set(str(adapter.ha_entity_id), state);
  }
  return states;
}

export function restingSources(config: JsonObject | null | undefined, current: CurrentSource[] | undefined): Map<string, Rest> {
  const bindings = asArray(config?.bindings).filter(isObject); const states = deviceStates(bindings, current); const resting = new Map<string, Rest>();
  for (const binding of bindings) {
    const adapter = asObject(binding.adapter);
    const rest = restOf(adapter, current?.find(item => item.source_id === binding.source_id), states.get(str(adapter.ha_entity_id)));
    if (rest) resting.set(str(binding.source_id), rest);
  }
  return resting;
}

/** The answer of a contract whose devices are resting. */
export const restAnswer = (rest: Rest): string => t(rest === 'off' ? 'ux.ask.deviceOff' : rest === 'colour' ? 'ux.ask.showsColour' : 'ux.ask.nothingPlays');

/** "Das Gerät ist aus, deshalb gibt es gerade keine Lautstärke." */
export function restText(rest: Rest, adapter: JsonObject): string {
  const key = `ux.sources.rest.${str(adapter.ha_attribute)}`;
  return t(`ux.sources.rest.${rest}`, { what: t(hasTranslation(key) ? key : 'ux.sources.rest.value') });
}
