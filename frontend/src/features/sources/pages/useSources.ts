import { useEffect, useState } from 'react';
import { asArray, asObject } from '@/features/authoring/model';
import { isObject } from '@/lib/json';
import { useEditorial } from '@/features/editorial/Editorial';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { useCalendarStatus } from '../CalendarSourceStatus';
import { useHaCatalog } from '../useHaCatalog';
import { sourceItems, useCurrentSources } from './model';

/** The sources of the current document with their latest reports, one request each. */
export function useSources() {
  const src = useAuthoringSource();
  const current = useCurrentSources();
  const ha = useHaCatalog(true, true);
  const hasCalendar = asArray(src.config?.bindings).some(binding => isObject(binding) && asObject(binding.adapter).kind === 'ha_calendar');
  const calendars = useCalendarStatus(hasCalendar);
  const editorial = useEditorial();
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const timer = window.setInterval(() => setNow(Date.now()), 30_000); return () => window.clearInterval(timer); }, []);
  const clock = Math.max(now, current.dataUpdatedAt);
  return {
    config: src.config,
    loading: src.loading,
    items: sourceItems(src.config, current.data, ha.entities, calendars.data, clock, id => editorial.item({ kind: 'source', id })),
    current, ha, calendars, now: clock,
  };
}
