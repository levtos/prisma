import { patchObject } from '@/features/authoring/ObjectActions';
import { asArray, asObject, str } from '@/features/authoring/model';
import { isObject, type Json, type JsonObject } from '@/lib/json';

export type ListKey = 'vacation_pattern' | 'sick_pattern' | 'absent_pattern';
export type WordLists = Record<ListKey, string[]>;

/** Stored words; an old single word or none at all means the delivered pair. */
export function patternsFor(value: unknown): string[] {
  if (Array.isArray(value)) return value.map(String);
  return typeof value === 'string' && value !== '*Urlaub*' ? [value] : ['*Urlaub*', '*Krank*'];
}

/** The words live in the wake settings of the one active sleep flow. */
export function wordOwner(config: Json | undefined): JsonObject | null {
  const owners = asArray(asObject(config).contracts).filter(isObject).filter(row => row.type_id === 'sleep.flow' && row.enabled !== false);
  return owners.length === 1 ? owners[0]! : null;
}

export function wordLists(owner: JsonObject) {
  const settings = asObject(asObject(owner.parameters).wake_settings);
  const old = patternsFor(settings.vacation_pattern);
  const single = typeof settings.vacation_pattern === 'string' && Number(owner.type_version ?? 1) === 1;
  const legacy = !Array.isArray(settings.sick_pattern);
  const isSick = (pattern: string) => pattern.trim().toLowerCase() === '*krank*';
  const lists: WordLists = {
    vacation_pattern: legacy && !single ? old.filter(pattern => !isSick(pattern)) : old,
    sick_pattern: legacy ? old.filter(isSick) : patternsFor(settings.sick_pattern),
    absent_pattern: Array.isArray(settings.absent_pattern) ? settings.absent_pattern.map(String) : [],
  };
  const keys: ListKey[] = single ? ['vacation_pattern'] : ['vacation_pattern', 'sick_pattern', 'absent_pattern'];
  return { lists, keys, single, legacy, old };
}

/** Stored whole-day titles that only mean "free" and have no kind of day yet. */
export function openTitles(owner: JsonObject): string[] {
  const settings = asObject(asObject(owner.parameters).wake_settings);
  const known = Object.values(wordLists(owner).lists).flat().map(pattern => shownWord(pattern).trim().toLowerCase());
  return asArray(settings.calendar_skip_titles).map(str).filter(title => title.trim() && title.toLowerCase() !== 'frei' && !known.includes(title.trim().toLowerCase()));
}

/** "*Urlaub*" reads as "Urlaub": the name of the appointment contains the word. */
export const shownWord = (pattern: string) => /^\*[^*]+\*$/.test(pattern) ? pattern.slice(1, -1) : pattern;
/** An untouched word keeps its stored form; a new one without a star matches inside the name. */
export const storedWord = (text: string, original?: string) => original !== undefined && text === shownWord(original) ? original : text.includes('*') || !text.trim() ? text.trim() : `*${text.trim()}*`;

export function patchWords(config: JsonObject, owner: JsonObject, lists: WordLists): JsonObject {
  const parameters = asObject(owner.parameters);
  const patterns = Object.fromEntries(wordLists(owner).keys.map(key => [key, lists[key].map(pattern => pattern.trim())]));
  return patchObject(config, 'contracts', 'contract_id', str(owner.contract_id), { parameters: { ...parameters, wake_settings: { ...asObject(parameters.wake_settings), ...patterns } } });
}
