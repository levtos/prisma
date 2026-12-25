import { asArray, str } from '@/features/authoring/model';
import { isObject, type JsonObject } from '@/lib/json';
import type { Envelope, Registry } from '@/lib/types';
import type { Plan, PlanPhase } from './model';

/**
 * A day phase of your own (UX §7.2a): any contract made from a blueprint takes part as
 * soon as it answers a list called "phases" whose entries have a name and a start.
 */
const MAIN: Record<string, string> = {
  early_morning: 'morning', morning: 'morning', late_morning: 'morning', forenoon: 'day', midday: 'day', afternoon: 'day', late_afternoon: 'day',
  early_evening: 'evening', evening: 'evening', late_evening: 'evening', early_night: 'evening', night: 'night',
};
const COLOURS = ['morning', 'day', 'evening', 'night'];

export interface PhaseContract { id: string; name: string; own: boolean; parameters: Record<string, unknown> }

/** Contracts that name the phases of a day, the built-in one first. */
export function phaseContracts(config: Registry | null | undefined, live: Record<string, Envelope> | null | undefined): PhaseContract[] {
  const rows = asArray(config?.contracts).filter(isObject).filter(row => row.enabled !== false);
  const entry = (row: JsonObject, own: boolean): PhaseContract => ({ id: str(row.contract_id), name: str(row.display_name), own, parameters: isObject(row.parameters) ? row.parameters : {} });
  return [
    ...rows.filter(row => row.type_id === 'day.phase').map(row => entry(row, false)),
    ...rows.filter(row => str(row.type_id).startsWith('blueprint.') && live?.[str(row.contract_id)]?.fields?.phases !== undefined).map(row => entry(row, true)),
  ];
}

const berlin = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Berlin', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' });
/** The moment as a clock in Germany shows it, with its offset, like the server writes it. */
export function localIso(at: number): string {
  const wall = berlin.format(at).replace(' ', 'T');
  const minutes = Math.round((Date.parse(`${wall}Z`) - at) / 60_000);
  return `${wall}+${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`;
}

/** The days a list of phases describes. An entry without an end lasts until the next one begins. */
export function ownDays(value: unknown): Plan[] {
  if (!Array.isArray(value)) return [];
  const rows = value.filter(isObject).map(row => ({ name: str(row.name), start: Date.parse(str(row.start)), end: Date.parse(str(row.end)), main: str(row.main), date: str(row.date) }))
    .filter(row => row.name && Number.isFinite(row.start)).sort((a, b) => a.start - b.start);
  const days = new Map<string, PlanPhase[]>();
  rows.forEach((row, position) => {
    const end = Number.isFinite(row.end) ? row.end : rows[position + 1]?.start;
    if (end === undefined || end <= row.start) return;
    const start = localIso(row.start); const date = row.date || start.slice(0, 10);
    const day = days.get(date) ?? [];
    day.push({ index: day.length, phase: row.name, main: COLOURS.includes(row.main) ? row.main : MAIN[row.name] ?? 'day', start, end: localIso(end), minutes: Math.round((end - row.start) / 6000) / 10 });
    days.set(date, day);
  });
  return [...days].map(([date, phases]) => ({ available: true, date, sunrise: '', sunset: '', standard: [], phases }));
}

/** The day that runs at a moment; it may have begun yesterday. */
export const dayAt = (days: Plan[], at: number): Plan | undefined => days.find(day => at >= Date.parse(day.phases[0]!.start) && at < Date.parse(day.phases.at(-1)!.end));
