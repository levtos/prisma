import { t } from '@/i18n';
import { useLive } from '@/lib/live-context';
import { POLL_MS, useActiveRevision, useDiagnostics, useHistory, useInfo } from '@/lib/queries';
import { classifySystem, type ConditionKind } from '@/lib/status';
import type { HistoryItem } from '@/lib/types';

/** How Prisma is doing, said once for every settings page. Only reported facts. */
export function useSystem() {
  const live = useLive(); const diagnostics = useDiagnostics(); const info = useInfo(); const active = useActiveRevision();
  const service = live.service ?? diagnostics.data?.service ?? null;
  const conditions = classifySystem({ service, connection: live.connection, hasActiveRegistry: active.data === undefined ? undefined : active.data !== null, apiFailure: diagnostics.isError ? 'unavailable' : null });
  const state = !service ? diagnostics.isError ? 'gone' : 'checking' : service.ready ? 'runs' : 'waits';
  return {
    service, info: info.data, conditions, state,
    checkedAt: diagnostics.dataUpdatedAt || undefined,
    ha: service ? service.ha === 'connected' : undefined,
    haGoneSince: service?.ha_disconnected_since ?? null,
    published: service?.publication_confirmed === true,
    paused: service?.projection_paused === true,
  };
}
export type System = ReturnType<typeof useSystem>;

export const headline = (system: System) => t(`ux.status.${system.state}`);

/** Where a condition can be solved, in the order of the settings pages. */
const SOLVED: Record<ConditionKind, string> = {
  empty_configuration: '/contracts/new', setup_incomplete: '/settings/installation', retention_missing: '/settings/retention',
  condition_unchecked: '/settings/system/all', overload: '/settings/diagnostics', readiness_pending: '/settings/connections',
  limited_source: '/settings/connections', publication_unconfirmed: '/settings/system/output', connection_lost: '/settings/connections',
  persistence_failure: '/settings/connections', system_fault: '/settings/diagnostics',
};
export const problems = (system: System) => system.conditions.map((condition, index) => ({ key: `${condition.kind}-${index}`, title: t(`ux.status.problem.${condition.kind}`), to: SOLVED[condition.kind] }));

const TIMES = ['published_at', 'received_at', 'at', 'created_at'] as const;
const timeOf = (item: HistoryItem) => TIMES.map(key => Date.parse(String(item[key] ?? ''))).find(Number.isFinite);
function newest(items: HistoryItem[]) {
  return items.reduce<{ at: number; item: HistoryItem } | undefined>((best, item) => { const at = timeOf(item); return at !== undefined && (!best || at > best.at) ? { at, item } : best; }, undefined);
}

/** The last answer Prisma sent out. */
export function useLastSent() {
  const history = useHistory('contracts', { limit: 20 }, true, POLL_MS);
  return newest(history.data?.pages.flatMap(page => page.items) ?? [])?.at;
}

/** The last report that came in, with the source it came from. */
export function useLastInput() {
  const history = useHistory('observations', { limit: 20, compact: true }, true, POLL_MS);
  const found = newest(history.data?.pages.flatMap(page => page.items) ?? []);
  return found && { at: found.at, sourceId: String(found.item.source_id ?? '') };
}
