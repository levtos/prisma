import { useEffect, useRef, useSyncExternalStore } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { t } from '@/i18n';
import { browserSession } from '@/lib/browser-session';
import { Button } from './ui/button';
import { Notice } from './ui/layout';

export function ConnectionNotice() {
  const session = useSyncExternalStore(browserSession.subscribe, browserSession.getSnapshot);
  const cache = useQueryClient();
  const lastRecovery = useRef(session.recoveries);
  useEffect(() => {
    if (lastRecovery.current === session.recoveries) return;
    lastRecovery.current = session.recoveries;
    void cache.invalidateQueries({}, { cancelRefetch: false });
  }, [cache, session.recoveries]);

  if (session.phase === 'recovering') return <Notice tone="info">{t('b39.connection.recovering')}</Notice>;
  return session.phase === 'reload'
    ? <Notice tone="warn"><p>{t('b22.connection.expired')}</p><Button onClick={() => location.reload()}>{t('b22.connection.reload')}</Button></Notice>
    : null;
}
