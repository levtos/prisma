import { useMemo } from 'react';
import { asArray, asObject } from '@/features/authoring/model';
import { useAsked } from '@/features/ask/useAsked';
import { useCalendarStatus } from '@/features/sources/CalendarSourceStatus';
import { refusedAssumptions } from '@/features/sources/pages/assumed';
import { useCurrentSources } from '@/features/sources/pages/model';
import { isObject } from '@/lib/json';
import { needItems } from './attention';

export function useNeeds() {
  const asked = useAsked(); const { config, live, now } = asked;
  const hasCalendar = asArray(config?.bindings).filter(isObject).some(item => asObject(item.adapter).kind === 'ha_calendar');
  const calendars = useCalendarStatus(hasCalendar);
  const current = useCurrentSources(); const refused = useMemo(() => refusedAssumptions(current.data), [current.data]);
  const needs = useMemo(() => needItems({ config, live: live.contracts, asked: asked.asked, calendars: calendars.data, haGoneSince: live.stale ? null : live.service?.ha_disconnected_since, heldValues: live.service?.ha_unbounded_values, refused, now }), [config, live, asked.asked, calendars.data, refused, now]);
  return { ...asked, needs };
}
