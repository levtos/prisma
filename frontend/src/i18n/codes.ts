import type { Issue } from '@/lib/api';
import { readableName } from '@/features/ask/shipped';
import { hasTranslation, t } from './index';

/** Only platform-owned enums are translated; user identifiers and values stay intact. */
export function codeLabel(code: unknown): string {
  const key = `codes.${String(code)}`;
  return hasTranslation(key) ? t(key) : t('common.unknownCode');
}
export const reasonLabel = codeLabel;

export function fieldLabel(name: string): string {
  const key = `fields.${name}`;
  const normalized = `fields.${name.replace(/([a-z])([A-Z])/g, '$1_$2').replace(/\s+/g, '_').toLowerCase()}`;
  if (hasTranslation(key) || hasTranslation(normalized)) return t(hasTranslation(key) ? key : normalized);
  const counted = /^([a-z]+(?:_[a-z]+)*_)(\d+)((?:_[a-z]+)*)$/.exec(name);
  const pattern = counted && `fields.${counted[1]}N${counted[3]}`;
  if (pattern && hasTranslation(pattern)) return t(pattern, { number: counted[2]! });
  return /^[a-z0-9]+(_[a-z0-9]+)+$/.test(name) ? readableName(name) : name;
}

/** The name of one setting. The same setting is called the same everywhere, whatever a template calls it. */
export const parameterLabel = (name: string, declared: unknown): string =>
  hasTranslation(`ux.parameter.${name}`) ? t(`ux.parameter.${name}`) : name === 'grace_s' || typeof declared !== 'string' || !declared ? fieldLabel(name) : fieldLabel(declared);

export function validationLabel(issue: Issue): string {
  const key = `validation.${issue.code}`;
  if (['immutable_source_type', 'immutable_source_catalog'].includes(issue.code) && issue.parameters?.field) {
    const { field, oldValue, newValue, revision } = issue.parameters;
    const value = (raw: string | null | undefined) => raw == null ? t('common.noUnit') : field === 'source_type' || field === 'value_schema/type' ? codeLabel(raw) : raw;
    return t('post1.validation.sourceConflict', { source: issue.parameters.source_name || issue.object_id, field: t(`post1.sourceField.${field}`), oldValue: value(oldValue), newValue: value(newValue), revision });
  }
  if (issue.code === 'contract_cycle') return t(key, { cycle: issue.message.split(': ').slice(1).join(': ') });
  if (hasTranslation(key)) return t(key, { source: issue.object_id ?? '—', ...issue.parameters,
    actual: codeLabel(issue.parameters?.actual), expected: codeLabel(issue.parameters?.expected),
    actualUnit: issue.parameters?.actualUnit || t('common.noUnit'), expectedUnit: issue.parameters?.expectedUnit || t('common.noUnit'),
  });
  return t('validation.unknown');
}
