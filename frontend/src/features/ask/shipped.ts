import { hasTranslation, t } from '@/i18n';

/**
 * Everyday wording for the templates Prisma ships, chosen by their type alone.
 * A template of your own has no entry and keeps its readable name.
 */
export const shippedText = (typeId: string, part: string, values?: Record<string, unknown>): string | null => {
  const key = `ux.type.${typeId}.${part}`;
  return hasTranslation(key) ? t(key, values) : null;
};

/** Some shipped templates carry their ID as name. A name you gave yourself always stays. */
export const isRawName = (typeId: string, name: string) => !name || name === typeId;

export const typeName = (typeId: string, name: string): string => isRawName(typeId, name) ? shippedText(typeId, 'name') ?? name : name;

export const answerWord = (typeId: string, value: unknown): string | null => typeof value === 'string' ? shippedText(typeId, `a.${value}`) : null;
