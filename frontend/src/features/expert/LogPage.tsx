import { PageHead, Row, Rows, TextButton, TextLink } from '@/components/ui/blocks';
import { Spinner } from '@/components/ui/layout';
import { itemTime } from '@/features/diagnostics/HistoryTab';
import { t } from '@/i18n';
import { codeLabel } from '@/i18n/codes';
import { describeError } from '@/lib/api';
import { isObject } from '@/lib/json';
import { useNow } from '@/lib/now';
import { useHistory } from '@/lib/queries';
import type { HistoryItem } from '@/lib/types';
import { whenLabel } from '@/lib/when';

/** Who changed what, newest first. An intent without a result stays marked as open. */
export default function LogPage() {
  const now = useNow(60_000);
  const events = useHistory('diagnostics', { limit: 50 });
  const items = events.data?.pages.flatMap(page => page.items) ?? [];
  const completed = new Set(items.filter(item => item.operation === 'token_rotated').map(item => String(item.rotation_id)));
  const line = (item: HistoryItem) => {
    if (item.operation === 'token_rotation_requested' && !completed.has(String(item.rotation_id))) return t('ux.log.open');
    const actor = isObject(item.actor) ? item.actor : null;
    return actor ? t('ux.log.by', { who: codeLabel(actor.role) }) : t('ux.log.unrecorded');
  };
  return <>
    <PageHead title={t('alpha7.nav.log')} sub={t('ux.log.sub')} />
    {events.isError ? <Rows><Row title={t('ux.log.failed')} sub={describeError(events.error)} /></Rows> : events.isPending ? <Spinner /> : <Rows>
      {items.length ? items.map(item => {
        const at = itemTime(item);
        return <Row key={item.id} title={t('ux.log.entry', { time: at ? whenLabel(at, now) : t('alpha7.time.unknown'), what: codeLabel(item.operation ?? item.kind) })} sub={line(item)} />;
      }) : <Row title={t('ux.log.none')} />}
    </Rows>}
    <div className="ux-actions mt-4 gap-x-5">
      {events.hasNextPage && <TextButton disabled={events.isFetchingNextPage} onClick={() => void events.fetchNextPage()}>{t('ux.happened.older')}</TextButton>}
      <TextLink to="/settings/log/all">{t('ux.settings.details')}</TextLink>
    </div>
  </>;
}
