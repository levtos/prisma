import { useEffect, useState } from 'react';
import { t } from '@/i18n';

export function ElapsedTime({ since }: { since: number }) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(timer);
  }, [since]);

  if (!Number.isFinite(since)) return null;
  const seconds = Math.max(0, Math.floor((now - since) / 1000));
  return <span role="timer" aria-live="off">{t('b38.elapsed', { seconds })}</span>;
}
