import { CalendarX, CircleAlert, CircleHelp, PlugZap, Radio, Wrench, type LucideIcon } from 'lucide-react';
import { hasTranslation, t } from '@/i18n';
import { asArray, asObject, str } from '@/features/authoring/model';
import { contractHref, sourceHref } from '@/features/authoring/ObjectReadLinks';
import { restOfContract, usable, type Asked } from '@/features/ask/ask';
import { mediaDetail, type Reports } from '@/features/ask/media';
import { readableName } from '@/features/ask/shipped';
import type { CalendarStatus } from '@/features/sources/CalendarSourceStatus';
import { consumersOfSource } from '@/features/authoring/usage';
import type { SourceItem } from '@/features/sources/pages/model';
import type { Rest } from '@/features/sources/pages/resting';
import { assumedHref } from '@/features/sources/pages/assumed';
import { problemAdvice, problemSources } from '@/features/overview/overviewModel';
import { isObject, type JsonObject } from '@/lib/json';
import type { Envelope, Reason, Registry } from '@/lib/types';
import { sinceText, whenText } from '@/lib/when';

/**
 * Everything that needs a person, each cause exactly once (UX §4). Contracts that
 * suffer from the same source share one entry. Only reported reasons are named.
 */
export interface NeedItem {
  id: string;
  icon: LucideIcon;
  title: string;
  text: string;
  /** Names of the contracts that are affected. */
  affects: string[];
  action: { to: string; label: string };
  why?: { title: string; steps: { title: string; sub?: string }[] };
  source?: { id: string; name: string; reason: string; calendar: boolean };
}
export interface AttentionInput {
  config: Registry | null | undefined;
  live: Record<string, Envelope> | null;
  asked: Asked[];
  calendars?: CalendarStatus[];
  haGoneSince?: string | null;
  /** Values without a deadline that stay as they are while Home Assistant is away. */
  heldValues?: number;
  /** Sources that stay unknown for no other reason than an assumed value. */
  refused?: ReadonlySet<string>;
  /** What the list of sources says about each of them: both lists are one. */
  sources?: SourceItem[];
  resting?: ReadonlyMap<string, Rest>;
  reports?: Reports;
  now: number;
}

const listed = new Intl.ListFormat('de-DE', { type: 'conjunction' });
export const affectedText = (names: string[]) => names.length ? t('ux.need.affects', { names: listed.format(names.length > 4 ? [...names.slice(0, 3), t('ux.need.more', { count: names.length - 3 })] : names) }) : '';
const both = (first: string, second: string) => t('ux.need.both', { first, second });
const CALENDAR = new Set(['calendar_coverage_missing']);

export function needItems({ config, live, asked, calendars = [], haGoneSince, heldValues = 0, refused = new Set(), sources: overview = [], resting, reports, now }: AttentionInput): NeedItem[] {
  const items: NeedItem[] = [];
  if (haGoneSince) items.push({ id: 'home-assistant', icon: PlugZap, title: t('ux.need.ha.title'), text: heldValues ? both(t('ux.need.ha.text', { when: sinceText(haGoneSince, now) }), t(heldValues === 1 ? 'ux.need.ha.heldOne' : 'ux.need.ha.held', { count: heldValues })) : t('ux.need.ha.text', { when: sinceText(haGoneSince, now) }), affects: [], action: { to: '/settings/connections', label: t('ux.day.unknown.status') } });

  const names = new Map(asked.map(item => [item.id, item])); const sources = asArray(config?.sources).filter(isObject); const bindings = asArray(config?.bindings).filter(isObject);
  const bySource = new Map<string, { contracts: Asked[]; reasons: Reason[] }>(); const alone: { contract: Asked; reasons: Reason[] }[] = [];
  for (const contract of asked) {
    if (!contract.enabled) continue;
    const envelope = live?.[contract.id];
    const reasons = envelope ? envelope.contract_health === 'degraded' ? Object.values(envelope.fields).flatMap(field => field.reasons) : [] : [];
    if (!reasons.length && envelope?.contract_health !== 'degraded') continue;
    if (envelope && restOfContract(contract.id, envelope, { config, resting })) continue;
    const roots = problemSources(reasons, config, contract.id);
    if (!roots.length) { alone.push({ contract, reasons }); continue; }
    for (const root of roots) if (!resting?.has(root)) { const entry = bySource.get(root) ?? { contracts: [], reasons: [] }; entry.contracts.push(contract); entry.reasons.push(...reasons.filter(reason => problemSources([reason], config, contract.id).includes(root))); bySource.set(root, entry); }
  }

  // One device, one card: the state and the title of a TV share the same decision.
  const devices = new Map<string, { id: string; affects: Set<string> }>();
  for (const id of refused) {
    const users = [...new Set([...bySource.get(id)?.contracts ?? [], ...consumersOfSource(config ?? {}, id).contracts.flatMap(key => names.get(key) ?? [])])].filter(contract => contract.enabled);
    if (!users.length) continue;
    const device = str(asObject(bindings.find(item => item.source_id === id)?.adapter).ha_entity_id) || id;
    const entry = devices.get(device) ?? { id, affects: new Set() }; for (const user of users) entry.affects.add(user.name); devices.set(device, entry);
  }
  for (const [device, { id, affects }] of devices) {
    const name = readableName(str(sources.find(item => item.source_id === id)?.display_name)) || t('ux.need.aSource');
    items.push({ id: `assumed:${device}`, icon: CircleHelp, title: t('ux.need.assumed.title', { name }), text: t('ux.need.assumed.text'), affects: [...affects], action: { to: assumedHref(id), label: t('ux.assumed.decide') },
      why: { title: t('ux.need.why.title'), steps: [{ title: t('ux.assumed.what') }, { title: t('ux.assumed.off') }] }, source: { id, name, reason: t('ux.sources.problem.assumed'), calendar: false } });
  }

  for (const [id, { contracts, reasons }] of bySource) {
    if (refused.has(id)) continue;
    const source = sources.find(item => item.source_id === id); const binding = bindings.find(item => item.source_id === id); const status = calendars.find(item => item.source_id === id);
    const calendar = asObject(binding?.adapter).kind === 'ha_calendar' || !!status || reasons.some(reason => CALENDAR.has(reason.code));
    const name = readableName(str(source?.display_name)) || t(calendar ? 'ux.need.aCalendar' : 'ux.need.aSource'); const codes = new Set(reasons.map(reason => reason.code));
    const row = overview.find(item => item.id === id); const unheard = !calendar && !!row?.problem && row.at === null;
    const kind = unheard ? row.manual ? 'empty' : 'never' : calendar ? status?.error_code || codes.has('input_unavailable') || codes.has('input_stale') ? 'calendar' : 'calendarGap' : codes.has('input_stale') ? 'stale' : codes.has('input_unavailable') || codes.has('dependency_unavailable') ? 'gone' : codes.has('invalid_value') ? 'invalid' : 'other';
    const since = reasons.map(reason => reason.since).filter(value => Number.isFinite(Date.parse(value))).sort()[0];
    const when = since && !unheard ? sinceText(since, now) : '';
    const day = calendar && contracts.some(contract => contract.typeId.startsWith('day.'));
    const base = when ? t(`ux.need.${kind}.since`, { when, name }) : t(`ux.need.${kind}.text`, { name });
    const wake = contracts.find(contract => contract.typeId === 'wake.plan_view');
    items.push({
      id: `source:${id}`, icon: calendar ? CalendarX : Radio, title: t(`ux.need.${kind}.title`, { name }), text: day ? both(base, t('ux.need.calendar.day')) : base, affects: contracts.map(contract => contract.name),
      action: { to: sourceHref(id), label: t(calendar ? 'ux.need.checkCalendar' : 'ux.day.unknown.check') },
      why: { title: wake ? t('ux.need.why.wake') : t('ux.need.why.title'), steps: [{ title: t('ux.need.sentence', { text: t(`ux.need.${kind}.title`, { name }) }), sub: status?.fetched_at ? t('ux.need.why.last', { when: whenText(status.fetched_at, now) }) : when ? t('ux.need.why.since', { when }) : undefined }, ...(wake ? [{ title: t('ux.need.why.tomorrow'), sub: t('ux.need.why.rule') }] : []), ...contracts.filter(contract => contract !== wake).map(contract => ({ title: contract.title, sub: t('ux.need.why.waits') }))] },
      source: { id, name, reason: t(`ux.need.${kind}.short`), calendar },
    });
  }
  for (const { contract, reasons } of alone) {
    const advice = problemAdvice(reasons, config, contract.id);
    items.push({ id: `contract:${contract.id}`, icon: CircleAlert, title: t('ux.need.contract.title', { name: contract.name }), text: both(advice.text, advice.advice), affects: [], action: { to: advice.to, label: advice.action } });
  }
  for (const row of calendars) if (row.coverage?.gap && row.coverage.message && !bySource.has(row.source_id)) {
    const name = readableName(str(sources.find(item => item.source_id === row.source_id)?.display_name)) || t('ux.need.aCalendar');
    items.push({ id: `coverage:${row.binding_id}`, icon: CalendarX, title: t('ux.need.calendarGap.title', { name }), text: row.coverage.message, affects: [], action: { to: sourceHref(row.source_id), label: t('ux.need.checkCalendar') }, source: { id: row.source_id, name, reason: t('ux.need.calendarGap.short'), calendar: true } });
  }
  // A source that is silent or broken for a contract that copes without it is the same task on every page.
  for (const row of overview) {
    const affects = row.contracts.flatMap(contract => names.get(contract.id)?.enabled ? [contract.name] : []);
    if (!row.problem || !affects.length || refused.has(row.id) || items.some(item => item.source?.id === row.id)) continue;
    const kind = row.calendar || row.at !== null ? null : row.manual ? 'empty' : 'never';
    items.push({ id: `source:${row.id}`, icon: row.icon, title: t(kind ? `ux.need.${kind}.title` : 'ux.need.source.title', { name: row.name }), text: kind ? t(`ux.need.${kind}.text`) : row.problem, affects, action: { to: sourceHref(row.id), label: t(row.calendar ? 'ux.need.checkCalendar' : 'ux.day.unknown.check') }, source: { id: row.id, name: row.name, reason: row.problem, calendar: row.calendar } });
  }
  // One new title can leave several contracts unfinished; it is one question, asked where the title is sorted in.
  const titles = new Set<string>();
  for (const [id, envelope] of Object.entries(live ?? {})) {
    // The standard counts for a new title until somebody sorts it in. As long as it gives an answer, nothing is missing.
    const open = Object.values(envelope.fields).filter(field => field.configuration?.complete === false && !(usable(field) && field.configuration.hints?.every(hint => hint.code === NEW_TITLE))); const contract = names.get(id);
    if (!open.length || !contract?.enabled || items.some(item => item.id === `contract:${id}`)) continue;
    const hints = open.flatMap(field => field.configuration?.hints ?? []); const row = asArray(config?.contracts).filter(isObject).find(item => item.contract_id === id);
    if (row && hints.length && hints.every(hint => hint.code === NEW_TITLE)) {
      const title = mediaDetail(row, envelope, { config, live, reports }); const key = title ?? contract.typeId;
      if (titles.has(key)) continue;
      titles.add(key);
      items.push({ id: `setup:${id}`, icon: Wrench, title: newTitle(row, title), text: t('ux.need.newTitle.text'), affects: [], action: { to: catalogHref(row, config), label: t('ux.need.newTitle.action') } });
      continue;
    }
    items.push({ id: `setup:${id}`, icon: Wrench, title: t('ux.need.setup.title', { name: contract.name }), text: hints.map(item => item.message).find(Boolean) || t('ux.need.setup.text'), affects: [], action: { to: contractHref(id), label: t('ux.need.setup.action') } });
  }
  return items;
}

const NEW_TITLE = 'catalog_assignment_missing';
/** The contract met a title that nobody has sorted in yet. */
export const waitsForTitle = (envelope: Envelope) => Object.values(envelope.fields).some(field => field.configuration?.hints?.some(hint => hint.code === NEW_TITLE));
/** "Neues Lied: … Wie laut soll es sein?" */
export function newTitle(contract: JsonObject, title: string | null): string {
  const key = `ux.need.newTitle.${str(contract.type_id)}`;
  return t(hasTranslation(key) ? key : 'ux.need.newTitle', { title: title ?? t('ux.need.newTitle.unnamed') });
}
/** The catalog a template looks its titles up in; without one the overview of all catalogs. */
export function catalogHref(contract: JsonObject, config: Registry | null | undefined): string {
  const definition = asArray(config?.definitions).filter(isObject).find(row => row.type_id === contract.type_id && row.type_version === contract.type_version);
  const found = /"catalog_id":"([^"]+)","definition_version":(\d+)/.exec(JSON.stringify(definition?.outputs ?? {}));
  return found ? `/sources/catalogs?catalog=${encodeURIComponent(`${found[1]}@${found[2]}`)}` : '/sources/catalogs';
}

/** "Eine Sache braucht dich" – the number words people use, digits from thirteen on. */
export function needTitle(count: number): string {
  if (count === 0) return t('ux.need.none');
  if (count === 1) return t('ux.need.one');
  const words = t('ux.need.words').split(' ');
  return t('ux.need.many', { count: words[count - 2] ?? String(count) });
}

