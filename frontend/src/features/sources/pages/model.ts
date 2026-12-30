import { useQuery } from '@tanstack/react-query';
import { Calendar, CalendarX2, CircleHelp, DoorClosed, Grid2x2, Pencil, Radio, type LucideIcon } from 'lucide-react';
import { t } from '@/i18n';
import { api } from '@/lib/api';
import { formatNumber } from '@/lib/format';
import { isObject } from '@/lib/json';
import { POLL_MS } from '@/lib/queries';
import type { HaEntity, Registry } from '@/lib/types';
import { spanOf, whenText } from '@/lib/when';
import { asArray, asObject, str, type FieldSchema } from '@/features/authoring/model';
import { stateWord, valueText } from '@/lib/valueText';
import { consumersOfSource } from '@/features/authoring/usage';
import { contractTitle } from '@/features/contracts/presentation';
import type { CalendarStatus } from '../CalendarSourceStatus';
import { effectiveRule, sensorTypeName } from '../freshness';
import { deviceStates, restOf, restText } from './resting';
import { readableName } from '@/features/ask/shipped';
import { roomName, sourceRoom, type EditorialRow } from '@/features/editorial/model';

export interface CurrentSource {
  source_id: string;
  value: unknown;
  forecast_points: number;
  availability: string;
  problem: string | null;
  /** Only assumed by the device: refused by the setting of the source, or admitted. */
  assumed?: 'refused' | 'accepted';
  received_at: string;
  measured_at: string | null;
  valid_until: string | null;
}

/**
 * Several pages read this list next to their own content. Anything but a list is a failed
 * request: the last good list stays, and no source is called silent because of it.
 */
export function currentSourceRows(answer: unknown): CurrentSource[] {
  if (!Array.isArray(answer)) throw new Error('sources_current_invalid');
  return answer.filter(row => isObject(row) && typeof row.source_id === 'string') as CurrentSource[];
}

export const useCurrentSources = () => useQuery({
  queryKey: ['sources', 'current'],
  queryFn: async () => currentSourceRows(await api<unknown>('sources/current', { workIntent: 'background' })),
  refetchInterval: POLL_MS,
});

/** One source as a person sees it. Names are never built from identifiers. */
export interface SourceItem {
  id: string;
  name: string;
  kind: string;
  room?: string;
  icon: LucideIcon;
  manual: boolean;
  calendar: boolean;
  /** The kind of report is not confirmed yet; nothing is guessed. */
  openKind: boolean;
  entityId?: string;
  bindingId?: string;
  value: string | null;
  at: number | null;
  until: number | null;
  contracts: { id: string; name: string }[];
  /** The device only assumes this value. */
  assumed?: 'refused' | 'accepted';
  /** The device is off or has nothing to do; that explains a missing or old value and is no task. */
  resting?: string;
  /** Why it needs a person; empty when it answers. */
  problem?: string;
  line: string;
}

export function sourceValue(value: unknown, kind: string | undefined, schema: FieldSchema, now: number, attribute = false): string {
  const unit = str(schema.unit);
  if (value !== null && value !== undefined && schema.type === 'enum') {
    const word = valueText(value, schema);
    return word.charAt(0).toLocaleUpperCase('de') + word.slice(1);
  }
  if (value === null || value === undefined || value === '') return t('ux.sources.noValue');
  if (typeof value === 'boolean') {
    if (kind === 'contact') return t(value ? 'ux.sources.open' : 'ux.sources.closed');
    return t(value ? 'alpha7.device.yes' : 'alpha7.device.no');
  }
  if (typeof value === 'number') return `${formatNumber(value)}${unit ? ` ${unit}` : ''}`;
  if (typeof value !== 'string') return t('ux.sources.manyValues');
  if (/^\d{4}-\d\d-\d\dT\d\d:\d\d/.test(value) && Number.isFinite(Date.parse(value))) return whenText(value, now);
  return (attribute ? null : stateWord(value)) ?? value;
}

export function agoText(at: number, now: number): string {
  const passed = now - at;
  if (passed < 60_000) return t('ux.sources.justNow');
  return passed < 120_000 ? t('ux.sources.oneMinuteAgo') : t('ux.sources.ago', { span: spanOf(passed) });
}

export function sourceItems(config: Registry | null | undefined, current: CurrentSource[] | undefined, entities: HaEntity[], calendars: CalendarStatus[] | undefined, now: number, rooms?: (id: string) => EditorialRow): SourceItem[] {
  if (!config) return [];
  const bindings = asArray(config.bindings).filter(isObject);
  const contractRows = asArray(config.contracts).filter(isObject);
  const states = deviceStates(bindings, current);
  return asArray(config.sources).filter(isObject).map(source => {
    const id = str(source.source_id);
    const own = bindings.filter(binding => binding.source_id === id);
    const adapter = asObject(own[0]?.adapter);
    const entityId = str(adapter.ha_entity_id) || undefined;
    const entity = entities.find(item => item.entity_id === entityId);
    const manual = source.origin === 'manual';
    const calendar = adapter.kind === 'ha_calendar';
    const sensorKind = source.sensor_kind_origin ? str(source.sensor_kind) : '';
    const state = entity?.current_value ?? states.get(entityId ?? '');
    const rest = restOf(adapter, current?.find(item => item.source_id === id), state);
    const openKind = !manual && !calendar && !sensorKind;
    const report = current?.find(item => item.source_id === id);
    const rule = effectiveRule(config, source);
    const at = report ? Date.parse(report.received_at) : null;
    const bounded = rule.mode === 'periodic_ttl' || rule.mode === 'report_heartbeat';
    const until = report?.valid_until ? Date.parse(report.valid_until) : at !== null && bounded && Number(rule.interval_s) > 0 ? at + Number(rule.interval_s) * 1000 : null;
    const status = calendars?.find(item => item.source_id === id);
    const value = report && !calendar ? report.forecast_points ? t('alpha9.valueOrigin.series', { count: report.forecast_points }) : sourceValue(report.value, sensorKind || undefined, asObject(source.value_schema) as unknown as FieldSchema, now, adapter.kind === 'ha_attribute') : null;
    // An exception that is only entered when needed is fine while empty or over.
    const onDemand = source.manual_structured_schema === 'wake_exception_v1';
    const idle = onDemand && (!report || until !== null && until <= now);
    const gone = report?.availability === 'unavailable' || report?.availability === 'absent';
    const emptyDetail = adapter.kind === 'ha_attribute' && report?.value === null && !gone && !report.forecast_points
      && (report.availability === 'available' || !!report.problem || !!state && !['unknown', 'unavailable'].includes(state));
    const lampOff = emptyDetail && state === 'off' && entityId?.startsWith('light.');
    const explanation = lampOff
      ? t('ux.sources.lampOff') : emptyDetail && !rest ? t('ux.sources.detailMissing') : undefined;
    const fault = idle ? undefined : calendar
      ? status?.error_code ? t('ux.sources.problem.calendar') : status?.coverage?.gap ? t('ux.sources.problem.coverage') : undefined
      : current === undefined ? undefined
      : !report ? t(manual ? 'ux.sources.problem.empty' : 'ux.sources.problem.silent')
      : gone ? t('ux.sources.problem.gone')
      : report.availability !== 'available' && !report.problem ? t('ux.sources.noValue')
      : report.problem ? t('ux.sources.problem.invalid')
      : report.assumed === 'refused' ? t('ux.sources.problem.assumed')
      : until !== null && until <= now ? t(manual ? 'ux.sources.problem.ended' : 'ux.sources.problem.old')
      : undefined;
    // Only a value that is missing or old needs the explanation; a value that counts speaks for itself.
    const resting = !gone && report?.assumed !== 'refused'
      ? lampOff ? explanation : fault && rest ? restText(rest, adapter) : undefined : undefined;
    const problem = resting ? undefined : explanation ?? fault;
    const line = problem ?? resting ?? (idle ? t('ux.sources.noException') : calendar ? t('ux.sources.calendarAnswers')
      : manual && until !== null ? t('ux.sources.validUntil', { time: whenText(until, now) })
      : value !== null && at !== null ? `${value} · ${agoText(at, now)}` : t('ux.sources.noValue'));
    return {
      id,
      name: readableName(str(source.display_name) || entity?.display_name || '') || t(manual ? 'ux.sources.aManual' : calendar ? 'ux.need.aCalendar' : 'ux.need.aSource'),
      kind: calendar ? t('ux.sources.kind.calendar') : manual ? t('ux.sources.kind.manual') : sensorKind ? sensorTypeName(config, sensorKind) : t('ux.sources.kind.open'),
      room: roomName(sourceRoom(rooms?.(id), entity)) || undefined,
      icon: calendar ? problem ? CalendarX2 : Calendar : manual ? Pencil : openKind ? CircleHelp : sensorKind === 'contact' ? Grid2x2 : sensorKind === 'door' ? DoorClosed : Radio,
      manual, calendar, openKind, entityId,
      bindingId: str(own[0]?.binding_id) || undefined,
      value: explanation ?? value, at, until,
      contracts: consumersOfSource(config, id).contracts.map(contract => ({ id: contract, name: contractTitle(contractRows.find(row => row.contract_id === contract), contract) })),
      assumed: report?.assumed, resting, problem, line,
    };
  });
}
