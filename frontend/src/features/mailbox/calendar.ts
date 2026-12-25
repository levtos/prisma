import { readableName } from '@/features/ask/shipped';
import { useQuery } from '@tanstack/react-query';
import { asArray, asObject, str } from '@/features/authoring/model';
import { useCalendarStatus, type CalendarStatus } from '@/features/sources/CalendarSourceStatus';
import { t } from '@/i18n';
import { api } from '@/lib/api';
import { isObject } from '@/lib/json';
import { POLL_MS, useActiveRevision } from '@/lib/queries';
import { clockOf, localDay } from '@/lib/when';

export interface DayAnswer { date: string; status: 'known' | 'unknown' | 'unavailable'; kinds: string[]; source_id: string | null }

export const useDay = (date: string) => useQuery({
  queryKey: ['sources', 'calendar-day', date], enabled: /^\d{4}-\d{2}-\d{2}$/.test(date), refetchInterval: POLL_MS,
  queryFn: () => api<DayAnswer>(`sources/calendar-day?date=${date}`),
});

export const tomorrow = () => localDay(Date.now() + 86_400_000);
const dayMonth = new Intl.DateTimeFormat('de-DE', { timeZone: 'Europe/Berlin', day: 'numeric', month: 'long' });
const full = new Intl.DateTimeFormat('de-DE', { timeZone: 'Europe/Berlin', weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
export const dayAndMonth = (value: string | number) => dayMonth.format(new Date(value));
export const fullDay = (date: string) => full.format(new Date(`${date}T12:00:00`));
export const moment = (value: string) => t('ux.mailbox.moment', { day: dayAndMonth(value), time: clockOf(value) });

export type ReadState = 'never' | 'old' | 'failing' | 'ok';
export const readState = (row: CalendarStatus | undefined): ReadState => !row?.fetched_at ? 'never' : !row.expires_at || Date.parse(row.expires_at) <= Date.now() ? 'old' : row.error_code ? 'failing' : 'ok';
export function readText(row: CalendarStatus | undefined): string {
  const state = readState(row);
  if (state === 'never') return t('ux.mailbox.read.never');
  return t(state === 'old' ? 'ux.mailbox.read.old' : 'ux.mailbox.read.valid', { read: moment(row!.fetched_at!), until: row!.expires_at ? moment(row!.expires_at) : '' });
}

/** Every connected calendar with its name, stored connection and last read. */
export function useCalendars() {
  const active = useActiveRevision();
  const status = useCalendarStatus();
  const config = active.data?.config;
  const bindings = asArray(config?.bindings).filter(isObject).filter(row => asObject(row.adapter).kind === 'ha_calendar');
  const calendars = bindings.map(binding => {
    const id = str(binding.source_id);
    const source = asArray(config?.sources).filter(isObject).find(row => row.source_id === id);
    return { id, name: readableName(str(source?.display_name)) || t('ux.need.aCalendar'), source, binding, status: status.data?.find(row => row.binding_id === binding.binding_id) };
  });
  return { active, config, calendars, status };
}
