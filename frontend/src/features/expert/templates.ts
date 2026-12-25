import { questionOfType } from '@/features/ask/ask';
import { shippedText, typeName } from '@/features/ask/shipped';
import { asArray, asObject, definitionKey, str } from '@/features/authoring/model';
import type { AuthoringSource } from '@/features/authoring/useAuthoringSource';
import { isBundled } from '@/features/contracts/bundledTemplates';
import { phaseName } from '@/features/dayphase/names';
import { stateWord } from '@/lib/valueText';
import { hasTranslation, t } from '@/i18n';
import { fieldLabel } from '@/i18n/codes';
import { isObject, type Json, type JsonObject } from '@/lib/json';
import type { useCapabilities } from '@/lib/queries';

/** One template as the start page and its own page show it: the newest version of a kind. */
export interface Template {
  typeId: string;
  version: number;
  name: string;
  shipped: boolean;
  /** Only your own templates carry a definition that can be edited. */
  definition: JsonObject | null;
  fields: Record<string, unknown>;
  /** Not yet part of any activated version. */
  draftOnly: boolean;
}

/** Every template Prisma ships has a question of its own (ask.test.ts); the sleep flow has none and is bundled. */
const isShipped = (typeId: string) => !!questionOfType(typeId) || isBundled(typeId);

export function templateList(src: AuthoringSource, caps: ReturnType<typeof useCapabilities>['data']): Template[] {
  const latest = new Map<string, Template>();
  const add = (entry: Omit<Template, 'name'> & { raw: string }) => {
    const { raw, ...rest } = entry;
    if ((latest.get(entry.typeId)?.version ?? -1) >= entry.version) return;
    latest.set(entry.typeId, { ...rest, name: typeName(entry.typeId, raw) || fieldLabel(entry.typeId) });
  };
  for (const type of caps?.types ?? []) {
    // Technical test types of the runtime are not templates a household picks.
    if (type.definition === undefined && !(type.schema as { fixture?: boolean }).fixture) add({ typeId: type.type_id, version: type.type_version, raw: '', shipped: true, definition: null, fields: type.schema.fields, draftOnly: false });
  }
  for (const definition of asArray(src.config?.definitions).filter(isObject)) {
    const typeId = str(definition.type_id);
    add({ typeId, version: Number(definition.type_version), raw: str(definition.display_name), shipped: isShipped(typeId), definition,
      fields: asObject(asObject(definition.schema).fields), draftOnly: !src.activatedVersions.has(definitionKey(definition)) });
  }
  return [...latest.values()].sort((a, b) => a.name.localeCompare(b.name, 'de'));
}

/** A state of the sleep flow or another value in everyday words; `null` when Prisma has none. */
export function valueWord(typeId: string, value: string): string | null {
  const flow = `ux.flow.state.${value}`;
  if (typeId.startsWith('sleep.') && hasTranslation(flow)) return t(flow);
  if (typeId === 'day.phase') return phaseName(value);
  return shippedText(typeId, `a.${value}`);
}

/** All answers of a template: your own words first, then the ones Prisma knows. A partial list would mislead, so it is all or nothing. */
export function answersOf(template: Template): string[] {
  const field = asObject(template.fields.value as Json);
  const legend = asObject(field.legend); const named = (value: string) => str(asObject(legend[value]).display_name) || (template.shipped ? valueWord(template.typeId, value) : stateWord(value));
  if (field.type === 'bool') return [t('ux.ask.yes'), t('ux.ask.no')];
  const words = asArray(field.value_catalog).map(value => named(String(value)));
  return words.length && words.every(Boolean) ? words as string[] : [];
}

export const joinWords = (words: string[]) => words.length < 2 ? words.join('') : t('ux.tpl.or', { list: words.slice(0, -1).join(', '), last: words.at(-1)! });

/** The one line below a template's name. */
export function templateLine(template: Template): string {
  if (!template.shipped) return template.draftOnly ? t('ux.tpl.draft') : t('ux.tpl.ownVersion', { version: template.version });
  if (template.typeId === 'sleep.flow') return t('ux.flow.line');
  const answers = answersOf(template);
  return questionOfType(template.typeId) ?? (answers.length ? joinWords(answers) : t('ux.tpl.shipped'));
}

export const templatePath = (typeId: string, version: number | string) => `/templates/details/${encodeURIComponent(typeId)}/${version}`;
