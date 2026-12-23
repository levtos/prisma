import { t } from '@/i18n';

/**
 * One field model for every mask (design 2.0 §3): label, help, unit, bounds and
 * the error that belongs to exactly this field. The model never contains an
 * internal key as visible text; `name` is only the lookup key.
 */
export type FieldKind = 'text' | 'integer' | 'number' | 'choice' | 'bool' | 'yesno' | 'instant';

export interface FieldChoice { value: string; label: string }
export interface FieldModel {
  name: string;
  kind: FieldKind;
  label: string;
  /** Every visible field carries help; a mask without it is not released. */
  help: string;
  unit?: string;
  required?: boolean;
  minimum?: number;
  maximum?: number;
  /** The value must be greater than this bound (e.g. "more than zero"). */
  exclusiveMinimum?: number;
  default?: number | string | boolean | null;
  choices?: FieldChoice[];
  /** Domain wording for a specific problem, replacing the generic sentence. */
  messages?: Partial<Record<'required' | 'instant' | 'choice' | 'number' | 'integer' | 'minimum' | 'maximum' | 'exclusiveMinimum', string>>;
}
export interface FieldError { code: string; message: string }
export type FieldValue = string | boolean;
export type FieldValues = Record<string, FieldValue>;
export type FieldErrors = Record<string, FieldError[]>;

interface Spec { type?: string; label: string; help: string; unit?: string; minimum?: number; maximum?: number; default?: number | string | boolean | null; required?: boolean }

/** Build a model from an interface-1 field description (inputs, settings). */
export function fieldFromSpec(name: string, spec: Spec, extra: Partial<FieldModel> = {}): FieldModel {
  const kind: FieldKind = extra.kind ?? (spec.type === 'integer' ? 'integer' : spec.type === 'number' ? 'number' : spec.type === 'bool' ? 'bool' : spec.type === 'boolean' ? 'yesno' : spec.type === 'instant' ? 'instant' : 'text');
  return { name, kind, label: spec.label, help: spec.help, unit: spec.unit, required: spec.required, minimum: spec.minimum, maximum: spec.maximum, default: spec.default, ...extra };
}

/** German masks accept a decimal comma; the stored value always uses a point. */
export function parseNumber(raw: string): number | null {
  const text = raw.trim().replace(',', '.');
  return /^-?\d+(\.\d+)?$/.test(text) ? Number(text) : null;
}

export const formatNumber = (value: number) => String(value).replace('.', ',');
const bound = (value: number, unit?: string) => `${formatNumber(value)}${unit ? ` ${unit}` : ''}`;

/** One sentence per problem: what is wrong and what you can do (UX §3.2). */
export function validateField(model: FieldModel, raw: FieldValue | undefined): FieldError[] {
  const value = raw ?? '';
  if (model.kind === 'bool') return [];
  const text = String(value).trim();
  const error = (code: keyof NonNullable<FieldModel['messages']>, parameters: Record<string, unknown> = {}): FieldError[] => [{ code, message: model.messages?.[code] ?? t(`field.error.${code}`, { label: model.label, ...parameters }) }];
  if (!text) return model.required ? error('required') : [];
  if (model.kind === 'choice') return model.choices?.some(choice => choice.value === text) ? [] : error('choice');
  if (model.kind === 'yesno') return text === 'true' || text === 'false' ? [] : error('choice');
  if (model.kind === 'instant') return Number.isNaN(Date.parse(text)) ? error('instant') : [];
  if (model.kind === 'text') return [];
  const number = parseNumber(text);
  if (number === null) return error('number');
  if (model.kind === 'integer' && !Number.isInteger(number)) return error('integer');
  if (model.exclusiveMinimum !== undefined && number <= model.exclusiveMinimum) return error('exclusiveMinimum', { bound: bound(model.exclusiveMinimum, model.unit) });
  if (model.minimum !== undefined && number < model.minimum) return error('minimum', { bound: bound(model.minimum, model.unit) });
  if (model.maximum !== undefined && number > model.maximum) return error('maximum', { bound: bound(model.maximum, model.unit) });
  return [];
}

export function validateAll(models: FieldModel[], values: FieldValues): FieldErrors {
  const errors: FieldErrors = {};
  for (const model of models) {
    const found = validateField(model, values[model.name]);
    if (found.length) errors[model.name] = found;
  }
  return errors;
}

/** The typed value to send, or undefined when the field is empty. */
export function typedValue(model: FieldModel, raw: FieldValue | undefined): number | string | boolean | undefined {
  if (model.kind === 'bool') return Boolean(raw);
  const text = String(raw ?? '').trim();
  if (!text) return undefined;
  if (model.kind === 'yesno') return text === 'true';
  // The control works in local time, stored moments are always UTC.
  if (model.kind === 'instant') return new Date(text).toISOString().replace('.000Z', 'Z');
  return model.kind === 'integer' || model.kind === 'number' ? parseNumber(text) ?? undefined : text;
}

export function initialValues(models: FieldModel[]): FieldValues {
  return Object.fromEntries(models.map(model => [model.name, model.kind === 'bool' ? model.default === true : model.default === undefined || model.default === null ? '' : typeof model.default === 'number' ? formatNumber(model.default) : String(model.default)]));
}
