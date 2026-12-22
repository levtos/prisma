import { dayAfter } from './barModel';

/** Calendar dates in plain German. `date` is always a local day "YYYY-MM-DD". */
const noon = (date: string) => new Date(`${date}T12:00:00Z`);
const format = (options: Intl.DateTimeFormatOptions) => { const formatter = new Intl.DateTimeFormat('de-DE', { ...options, timeZone: 'UTC' }); return (date: string) => formatter.format(noon(date)); };
export const dayName = format({ day: 'numeric', month: 'long' });
export const longDay = format({ weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
export const dayAndYear = format({ day: 'numeric', month: 'long', year: 'numeric' });
export const shortMonth = (date: string) => format({ month: 'long' })(date).slice(0, 3);
export const validDate = (value: string | null): value is string => !!value && /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(noon(value).getTime());

/** The beginnings of the four seasons as fixed reference days. */
export const SEASON_DAYS = ['03-21', '06-21', '09-23', '12-21'] as const;
const hour = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Berlin', hour: '2-digit', hourCycle: 'h23' });
/** Days on which the clock changes, read from the browser's time zone data. */
export function clockChanges(year: number): string[] {
  const result: string[] = [];
  for (let date = `${year}-01-01`; date.startsWith(String(year)); date = dayAfter(date)) if (hour.format(new Date(`${date}T00:00:00Z`)) !== hour.format(new Date(`${dayAfter(date)}T00:00:00Z`))) result.push(date);
  return result;
}
