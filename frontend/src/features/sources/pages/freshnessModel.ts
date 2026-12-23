import { asArray, asObject, str } from '@/features/authoring/model';
import { hasTranslation, t } from '@/i18n';
import { durationText } from '@/lib/duration';
import { isObject, type JsonObject } from '@/lib/json';
import type { Registry } from '@/lib/types';
import { effectiveRule, sensorTypes } from '../freshness';
import type { SourceItem } from './model';

export interface KindGroup {
  key: string;
  kind: string;
  /** Plural heading, or the shared rule's own name when a kind has several. */
  title: string;
  name: string;
  template?: JsonObject;
  rule: JsonObject;
  sources: SourceItem[];
  /** Sources of this kind that keep their own time. */
  own: SourceItem[];
}

export const singleRulePath = (sourceId: string) => `/sources/freshness/source/${encodeURIComponent(sourceId)}`;
export const sharedRulePath = (group: KindGroup) => group.template ? `/sources/freshness/rule/${encodeURIComponent(str(group.template.template_id))}` : '/sources/freshness/share';

export function ruleDuration(rule: JsonObject): string {
  if (rule.mode === 'event_stateful') return t('ux.freshness.untilNext');
  return rule.interval_s == null ? t('ux.freshness.mixed') : durationText(Number(rule.interval_s));
}

const sameTime = (left: JsonObject, right: JsonObject) => left.mode === right.mode && (left.interval_s ?? null) === (right.interval_s ?? null);

export function kindGroups(config: Registry | null | undefined, items: SourceItem[]): KindGroup[] {
  if (!config) return [];
  const rows = new Map(asArray(config.sources).filter(isObject).map(row => [str(row.source_id), row]));
  const templates = asArray(config.freshness_templates).filter(isObject);
  return sensorTypes(config).flatMap(({ sensor_kind: kind, display_name: name }) => {
    const sources = items.filter(item => !item.manual && !item.calendar && !item.openKind && rows.get(item.id)?.sensor_kind === kind);
    const matching = templates.filter(row => row.sensor_kind === kind);
    if (!sources.length && !matching.length) return [];
    const plural = `ux.freshness.plural.${kind}`;
    // A renamed kind keeps the name its owner gave it.
    const title = hasTranslation(plural) && name === t(`b4.${kind}`) ? t(plural) : name;
    const rules = sources.map(item => effectiveRule(config, rows.get(item.id)!));
    const common = rules.length && rules.every(rule => sameTime(rule, rules[0]!)) ? rules[0]! : {};
    const own = sources.filter(item => { const row = rows.get(item.id)!; const selection = asObject(row.freshness_selection); return selection.kind === 'own' || !selection.kind && !!row.freshness; });
    if (matching.length <= 1) return [{ key: kind, kind, title, name, template: matching[0], rule: matching[0] ? asObject(matching[0].rule) : common, sources, own }];
    return matching.map(template => ({
      key: str(template.template_id), kind, title: str(template.display_name) || title, name, template, rule: asObject(template.rule), own,
      sources: sources.filter(item => { const selection = asObject(rows.get(item.id)!.freshness_selection); return (selection.template_id ?? selection.comparison_template_id) === template.template_id; }),
    }));
  });
}
