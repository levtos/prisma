import { useEffect, useState } from 'react';

let hours: 24 | 168 = 24;
const listeners = new Set<(value: 24 | 168) => void>();

/** One selection for all contract charts; a fixed duration, never a sample count. */
export function useHistoryWindow() {
  const [selected, setSelected] = useState(hours);
  useEffect(() => { listeners.add(setSelected); return () => { listeners.delete(setSelected); }; }, []);
  return { hours: selected, select: (next: 24 | 168) => { hours = next; for (const notify of listeners) notify(next); } };
}

/** The shown bounds: up to the newest thing known, as long as the chosen period. */
export function windowBounds(until: string | undefined, hours: number, now: number) {
  const known = Date.parse(until ?? ''); const end = Number.isFinite(known) ? known : now;
  return { since: end - hours * 3_600_000, until: end };
}
