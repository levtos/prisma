import { hasTranslation, t } from '@/i18n';
import type { FieldSchema } from '@/features/authoring/model';

/**
 * Everyday wording for the templates Prisma ships, chosen by their type alone.
 * A template of your own has no entry and keeps its readable name.
 */
export const shippedText = (typeId: string, part: string, values?: Record<string, unknown>): string | null => {
  const key = `ux.type.${typeId}.${part}`;
  return hasTranslation(key) ? t(key, values) : null;
};

/**
 * Stored values some shipped templates were given while Prisma was built; nobody
 * chose them. They are compared, never shown, so they are not interface text.
 */
const STORED_BY_BUILD = new Set(['Tagesphase M9.2', 'Schlafablauf (intern)']);
/** Some shipped templates carry their ID as name. A name you gave yourself always stays. */
export const isRawName = (typeId: string, name: string) => !name || name === typeId || STORED_BY_BUILD.has(name);

export const typeName = (typeId: string, name: string): string => isRawName(typeId, name) ? shippedText(typeId, 'name') ?? (hasTranslation(`fields.${typeId}`) ? t(`fields.${typeId}`) : readableName(name)) : readableName(name);

const TECHNICAL = /^([a-z0-9]+(?:[_.][a-z0-9]+)+)(?:\s*:\s*(\S.*))?$/;
/**
 * A name somebody took over from a technical one ("homepods_state: Medienzustand") in readable words
 * ("HomePods: Medienzustand"). Only the label: what is stored and the ID stay as they are.
 */
export function readableName(name: string): string {
  const [, technical, rest] = TECHNICAL.exec(name.trim()) ?? [];
  if (!technical) return name;
  const parts = technical.split(/[_.]/); const things = parts.filter(part => !hasTranslation(`ux.nameWord.${part}`));
  const word = (part: string) => ['ux.nameThing.', 'ux.nameWord.'].map(key => key + part).filter(hasTranslation).map(key => t(key))[0] ?? part.charAt(0).toLocaleUpperCase('de') + part.slice(1);
  return rest ? [things.map(word).join(' '), rest].filter(Boolean).join(': ') : parts.map(word).join(' ');
}

/** "Does not apply" in the words of the contract: its own text first, then the shipped one. */
export const notApplicableText = (typeId: string, schema?: FieldSchema): string =>
  typeof schema?.not_applicable_text === 'string' && schema.not_applicable_text.trim() || shippedText(typeId, 'na') || t(typeId.startsWith('media.') ? 'ux.ask.nothingPlays' : 'ux.ask.notApplicable');

export const answerWord = (typeId: string, value: unknown): string | null => typeof value === 'string' ? shippedText(typeId, `a.${value}`) : null;
