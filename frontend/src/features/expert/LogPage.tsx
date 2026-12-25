import { PageHead, Row, Rows, TextButton, TextLink } from '@/components/ui/blocks';
import { useMemo } from 'react';
import { Spinner } from '@/components/ui/layout';
import { typeCatalog } from '@/features/authoring/catalog';
import { authorText, contractName, operationText, stateSummary } from '@/features/changes/words';
import { itemTime } from '@/features/diagnostics/HistoryTab';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { useNow } from '@/lib/now';
import { useActiveRevision, useCapabilities, useHistory, useRevisions } from '@/lib/queries';
import type { HistoryItem } from '@/lib/types';
import { whenLabel } from '@/lib/when';

interface Entry { id: string; at: string | null; what: string; who: string; to?: string }
/** These only repeat that a state was adopted; the state itself says what changed. */
const ADOPTED = ['activate', 'rollback', 'extension_switch'];
/** Who changed what, newest first. An intent without a result stays marked as open. */
export default function LogPage() {
  const now = useNow(60_000);
  const events = useHistory('diagnostics', { limit: 50 });
  const revisions = useRevisions(); const active = useActiveRevision(); const caps = useCapabilities();
  const items = useMemo(() => events.data?.pages.flatMap(page => page.items) ?? [], [events.data]);
  const states = useMemo<Entry[]>(() => {
    const rows = [...revisions.data ?? []].sort((a, b) => b.revision - a.revision); const types = typeCatalog(caps.data, rows[0]?.config);
    return rows.map((row, index) => ({ id: `state-${row.revision}`, at: row.created_at || null, what: stateSummary(row, rows[index + 1], types), who: authorText(row.actor), to: `/changes/all/versions?revision=${row.revision}` }));
  }, [revisions.data, caps.data]);
  const entries = useMemo(() => {
    const completed = new Set(items.filter(item => item.operation === 'token_rotated').map(item => String(item.rotation_id)));
    const known = new Set((revisions.data ?? []).map(row => row.revision));
    const line = (item: HistoryItem): Entry => {
      const open = item.operation === 'token_rotation_requested' && !completed.has(String(item.rotation_id));
      const contract = typeof item.contract_id === 'string' ? contractName(active.data?.config, item.contract_id) : '';
      const what = operationText(item.operation ?? item.kind);
      return { id: item.id, at: itemTime(item), what: contract ? t('ux.log.about', { what, name: contract }) : what, who: open ? t('ux.log.open') : authorText(item.actor) };
    };
    const own = items.filter(item => !(ADOPTED.includes(String(item.operation)) && known.has(Number(item.revision)))).map(line);
    // States reach further back than the entries loaded so far; they wait until the entries have caught up.
    const reach = events.hasNextPage ? Math.min(...own.map(entry => Date.parse(entry.at ?? '')).filter(Number.isFinite)) : -Infinity;
    return [...own, ...states.filter(entry => Date.parse(entry.at ?? '') >= reach || !entry.at && reach === -Infinity)].sort((a, b) => (Date.parse(b.at ?? '') || 0) - (Date.parse(a.at ?? '') || 0));
  }, [items, states, revisions.data, active.data, events.hasNextPage]);
  return <>
    <PageHead title={t('alpha7.nav.log')} sub={t('ux.log.sub')} />
    {events.isError ? <Rows><Row title={t('ux.log.failed')} sub={describeError(events.error)} /></Rows> : events.isPending || revisions.isPending ? <Spinner /> : <Rows>
      {entries.length ? entries.map(entry => <Row key={entry.id} title={t('ux.log.entry', { time: entry.at ? whenLabel(entry.at, now) : t('alpha7.time.unknown'), what: entry.what })} sub={entry.who} to={entry.to} />)
        : <Row title={t('ux.log.none')} />}
    </Rows>}
    <div className="ux-actions mt-4 gap-x-5">
      {events.hasNextPage && <TextButton disabled={events.isFetchingNextPage} onClick={() => void events.fetchNextPage()}>{t('ux.happened.older')}</TextButton>}
      <TextLink to="/settings/log/all">{t('ux.settings.details')}</TextLink>
    </div>
  </>;
}
