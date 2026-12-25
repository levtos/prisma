import { readableName } from '@/features/ask/shipped';
import { contractTitle } from '@/features/contracts/presentation';
import { fieldLabel } from '@/i18n/codes';
import { isObject, type JsonObject } from '@/lib/json';
import { asArray, str } from './model';
import { OBJECT_COLLECTIONS, type ObjectKindName } from './objectSave';
import { resolveRef } from './usage';

type Config = JsonObject | null | undefined;
/** The readable name of a saved object; its ID only when it never got a name. */
export function nameOfObject(config: Config, kind: ObjectKindName, id: string): string {
  const { collection, id: key } = OBJECT_COLLECTIONS.find(item => item.kind === kind)!;
  const row = asArray(config?.[collection]).filter(isObject).find(item => item[key] === id);
  return kind === 'contract' ? contractTitle(row, id) : readableName(str(row?.display_name)) || id;
}
/** The readable name of what an input points to, with the field only when it is not the main value. */
export const nameOfReference = (config: Config) => (reference: string): string => {
  const target = resolveRef(reference, config);
  if (!target) return reference;
  const name = nameOfObject(config, target.kind, target.id);
  return target.field && target.field !== 'value' ? `${name} · ${fieldLabel(target.field)}` : name;
};
