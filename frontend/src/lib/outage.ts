import { useEffect, useState } from 'react';
import type { LiveSnapshot } from './live';

/**
 * How to speak about a missing connection. A short gap is not worth a word, then
 * it is being checked, and only a lasting one is called an outage.
 */
export type Outage = 'none' | 'checking' | 'offline';
const QUIET = 1_500; const PATIENCE = 8_000;

export function useOutage({ stale, connection }: Pick<LiveSnapshot, 'stale' | 'connection'>): Outage {
  const [state, setState] = useState<Outage>('none');
  useEffect(() => {
    if (!stale) { setState('none'); return; }
    const timers = [setTimeout(() => setState(current => current === 'offline' ? current : 'checking'), QUIET), setTimeout(() => setState('offline'), PATIENCE)];
    return () => timers.forEach(clearTimeout);
  }, [stale]);
  return !stale ? 'none' : connection === 'offline' || connection === 'mismatch' ? 'offline' : state;
}
