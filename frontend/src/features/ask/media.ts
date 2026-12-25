import { asArray, asObject, str } from '@/features/authoring/model';
import { resolveRef } from '@/features/authoring/usage';
import { t } from '@/i18n';
import { isObject, type JsonObject } from '@/lib/json';
import type { Envelope, FieldValue, Registry } from '@/lib/types';

/** The last report of a source, as the list of sources delivers it. */
export type Reports = ReadonlyMap<string, unknown>;
interface Context { config: Registry | null | undefined; live: Record<string, Envelope> | null | undefined; reports?: Reports }
/** What really plays. A device that is off keeps its old title, so a title counts only while something plays or pauses. */
interface Playing { title?: string; artist?: string; app?: string; state?: string }

const PLAYS = new Set(['playing', 'paused', 'buffering']);
const RESTS = new Set(['off', 'idle', 'standby', 'offline', 'rest_mode', 'unavailable']);
const ATTRIBUTES: Record<string, keyof Playing> = { media_title: 'title', media_artist: 'artist', app_name: 'app' };
const MEDIA_INPUTS = ['state', 'title', 'applicable', 'active', 'uri', 'playing', 'pc', 'scene', 'device'];
const DEPTH = 4;

const answered = (field: FieldValue | undefined) => field && (field.status === 'valid' || field.status === 'held') ? field.value : undefined;
const words = (value: unknown) => typeof value === 'string' && value.trim() && value !== 'None' ? value.trim() : undefined;
/** The first that knows something wins; nobody overwrites it. */
const join = (into: Playing, more: Playing) => { for (const key of ['title', 'artist', 'app', 'state'] as const) into[key] ??= more[key]; return into; };

/** Everything the same player reports next to this source: title, artist, app and state. */
function besides(sourceId: string, context: Context): Playing {
  const bindings = asArray(context.config?.bindings).filter(isObject);
  const entity = str(asObject(bindings.find(row => row.source_id === sourceId)?.adapter).ha_entity_id);
  const found: Playing = {};
  if (!/^media_player\./.test(entity)) return found;
  for (const binding of bindings) {
    const adapter = asObject(binding.adapter); if (adapter.ha_entity_id !== entity) continue;
    const key = adapter.kind === 'ha_state' ? 'state' : ATTRIBUTES[str(adapter.ha_attribute)];
    if (key) found[key] ??= words(context.reports?.get(str(binding.source_id)));
  }
  return found;
}
function ofReference(ref: string, context: Context, depth: number): Playing {
  const target = resolveRef(ref, context.config);
  if (!target || depth > DEPTH) return {};
  if (target.kind === 'source') return besides(target.id, context);
  const contract = asArray(context.config?.contracts).filter(isObject).find(row => row.contract_id === target.id);
  return contract ? playing(contract, context.live?.[target.id], context, depth + 1) : {};
}
function valueOf(ref: string, context: Context): unknown {
  const target = resolveRef(ref, context.config);
  return target?.kind === 'source' ? context.reports?.get(target.id) : target ? answered(context.live?.[target.id]?.fields[target.field ?? 'value']) : undefined;
}

function playing(contract: JsonObject, envelope: Envelope | null | undefined, context: Context, depth = 0): Playing {
  const typeId = str(contract.type_id); const fields = envelope?.fields ?? {}; const value = answered(fields.value);
  const refs = new Map(asArray(contract.inputs).filter(isObject).map(input => [str(input.name), str(input.ref)]));
  const read = (name: string) => refs.has(name) ? words(valueOf(refs.get(name)!, context)) : undefined;
  if (typeId === 'media.lead_device' || typeId === 'media.activity_flow') {
    const device = typeId === 'media.lead_device' ? str(value) : value === 'gaming' ? 'ps5' : value === 'streaming' ? 'appletv' : '';
    return device ? join({ title: read(`${device}_title`), state: words(answered(fields.playback)) }, refs.has(device) ? ofReference(refs.get(device)!, context, depth) : {}) : {};
  }
  if (typeId === 'media.stash_class') {
    const slots = [...refs].filter(([name]) => /^slot_\d+_active$/.test(name) && valueOf(refs.get(name)!, context) === true).map(([, ref]) => ofReference(ref, context, depth));
    const titles = slots.map(slot => slot.title).filter(Boolean);
    if (titles.length) return { title: titles.join(', '), state: slots.length === 1 ? slots[0]!.state : undefined };
  }
  const own: Playing = { title: words(answered(fields.title)) ?? read('title'), artist: words(answered(fields.artist)) ?? read('artist'),
    state: typeId === 'media.device_state' ? words(value) : refs.has('state') ? read('state') : undefined };
  for (const name of MEDIA_INPUTS) if (refs.has(name)) join(own, ofReference(refs.get(name)!, context, depth));
  return own;
}

/** "Titel – Interpret", with "pausiert" while it is paused; null when nothing plays or nobody named it. */
export function mediaDetail(contract: JsonObject, envelope: Envelope, context: Context): string | null {
  const now = playing(contract, envelope, context);
  if (now.state && RESTS.has(now.state)) return null;
  const name = now.title ? now.artist && now.artist !== now.title ? t('ux.media.track', { title: now.title, artist: now.artist }) : now.title : now.state && PLAYS.has(now.state) ? now.app : undefined;
  return name ? now.state === 'paused' ? t('ux.media.paused', { name }) : name : null;
}
