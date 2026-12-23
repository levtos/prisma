import { useSyncExternalStore } from 'react';
import { t } from '@/i18n';
import { browserSession } from '@/lib/browser-session';
import { useNow } from '@/lib/now';
import { budgetWaitingUntil, subscribeBudgetWait } from '@/lib/request-budget';
import { Button } from './ui/button';
import { Notice } from './ui/layout';

/** Whoever has to wait is told so, with the time that is left. Reloading does not restart it. */
function WaitNotice({ until }: { until: number }) {
  const now = useNow(1000);
  return <Notice tone="info">{t('ux.wait.busy', { seconds: Math.max(1, Math.ceil((until - now) / 1000)) })}</Notice>;
}

export function ConnectionNotice() {
  const session = useSyncExternalStore(browserSession.subscribe, browserSession.getSnapshot);
  const until = useSyncExternalStore(subscribeBudgetWait, budgetWaitingUntil);
  if (session.phase === 'recovering') return <Notice tone="info">{t('b39.connection.recovering')}</Notice>;
  if (session.phase === 'reload') return <Notice tone="warn"><p>{t('b22.connection.expired')}</p><Button onClick={() => location.reload()}>{t('b22.connection.reload')}</Button></Notice>;
  return until ? <WaitNotice until={until} /> : null;
}
