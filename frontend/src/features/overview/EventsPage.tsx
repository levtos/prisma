import { Actions, BackLink, Card, PageHead, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { useNow } from '@/lib/now';
import { whenText } from '@/lib/when';
import { HappenedRows } from './blocks';
import { useHappened } from './useHappened';

export default function EventsPage() {
  const now = useNow(); const { events, pending, failed, more, loading, loadMore } = useHappened({ activations: true });
  const oldest = events.at(-1);
  return <>
    <BackLink to="/">{t('alpha7.nav.overview')}</BackLink>
    <PageHead title={t('ux.happened.all')} sub={oldest && t('ux.happened.since', { when: whenText(oldest.at, now) })} />
    {failed && <p role="alert" className="mb-3 text-bad">{t('ux.happened.failed')}</p>}
    {pending ? <Card><Spinner /></Card> : events.length ? <HappenedRows events={events} now={now} /> : <Card>{t('ux.happened.never')}</Card>}
    <Actions className="mt-3 gap-x-5">{more && <Button disabled={loading} onClick={() => void loadMore()}>{t(loading ? 'ux.loading' : 'ux.happened.older')}</Button>}<TextLink to="/settings/log">{t('alpha7.overview.allLog')}</TextLink></Actions>
  </>;
}
