import { useSyncExternalStore } from 'react';
import { formatNumber, parseNumber, type FieldModel } from '@/components/field/model';
import { t } from '@/i18n';
import { phaseName } from './names';

/** Day phases of M9.2: twelve phases, three forms, 36 weights ("Teile"). */
export const FORMS = ['summer', 'transition', 'winter'] as const;
export type Form = (typeof FORMS)[number];
export const PHASE_IDS = ['early_morning', 'morning', 'late_morning', 'forenoon', 'midday', 'afternoon', 'late_afternoon', 'early_evening', 'evening', 'late_evening', 'early_night', 'night'] as const;
/** First phase after sunrise and first phase after sunset, per form (mirrors solar.ANCHORS). */
const ANCHORS: Record<Form, [number, number]> = { summer: [0, 9], transition: [1, 8], winter: [3, 6] };

export const weightName = (form: Form, index: number) => `${form}_${index}`;
/** Weight number -> phase it belongs to, and whether it lies between sunrise and sunset. */
export function phaseOf(form: Form, index: number): { phase: (typeof PHASE_IDS)[number]; daytime: boolean } {
  const [first, evening] = ANCHORS[form];
  const length = evening - first;
  return index < length ? { phase: PHASE_IDS[first + index]!, daytime: true } : { phase: PHASE_IDS[(evening + index - length) % 12]!, daytime: false };
}

export interface PlanPhase { index: number; phase: string; main: string; start: string; end: string; minutes: number }
export interface Plan { available: boolean; reason?: string; date: string; season?: number; sunrise: string; sunset: string; standard: number[][]; phases: PlanPhase[] }
export interface Extreme { date: string; value: number }
export interface YearRow { phase: string; earliest: Extreme; latest: Extreme; shortest: Extreme; longest: Extreme }
export interface YearReport {
  available?: boolean; reason?: string; year: number; minimum_minutes: number; days: number; phases: YearRow[];
  clock_changes: string[]; problem_count: number; problems: { date: string; phase: string; minutes: number }[]; ok: boolean;
}

export type Weights = Record<string, string>;
export const standardWeights = (standard: number[][]): Weights =>
  Object.fromEntries(FORMS.flatMap((form, row) => standard[row]!.map((value, index) => [weightName(form, index), formatNumber(value)])));

/** Fields of one form, each with help, unit and the domain wording for "more than zero". */
export function weightFields(form: Form, standard: Weights): FieldModel[] {
  const positive = t('dayphase.part.positive');
  return Array.from({ length: 12 }, (_, index) => {
    const name = weightName(form, index);
    const phase = phaseName(phaseOf(form, index).phase);
    return { name, kind: 'number' as const, label: t('dayphase.part', { phase }), help: t('dayphase.part.help', { standard: standard[name] ?? '' }), unit: t('dayphase.part.unit'), required: true, exclusiveMinimum: 0, default: standard[name], messages: { required: positive, number: positive, exclusiveMinimum: positive } };
  });
}

/** The parameters to send: numbers only. Valid input is checked before this is called. */
export function numbers(values: Weights): Record<string, number> {
  return Object.fromEntries(Object.entries(values).flatMap(([name, raw]) => { const value = parseNumber(raw); return value === null ? [] : [[name, value]]; }));
}
export const draftKey = (values: Weights) => JSON.stringify(Object.keys(values).sort().map(name => [name, parseNumber(values[name]!)]));

/** Local clock of a planned time, rounded to the full minute, so that one moment always reads the same. */
export const clockOf = (iso: string) => { const minute = Number(iso.slice(11, 13)) * 60 + Number(iso.slice(14, 16)) + (Number(iso.slice(17, 19)) >= 30 ? 1 : 0); return wallClock(minute % 1440); };
export const dateOf = (iso: string) => iso.slice(0, 10);
/** "HH:MM" for minutes since midnight; more than one day or less than zero gets the matching hint. */
export function wallClock(minutes: number): string {
  const day = ((Math.round(minutes) % 1440) + 1440) % 1440;
  const text = `${String(Math.floor(day / 60)).padStart(2, '0')}:${String(day % 60).padStart(2, '0')}`;
  return minutes >= 1440 ? `${text} ${t('dayphase.nextDay')}` : minutes < 0 ? `${text} ${t('dayphase.previousDay')}` : text;
}

/* The unsaved draft survives a change between "Zeiten ändern" and "Jahresvorschau". */
interface DraftState { values: Weights | null; checked: { key: string; report: YearReport } | null }
let state: DraftState = { values: null, checked: null };
const listeners = new Set<() => void>();
const publish = (next: DraftState) => { state = next; listeners.forEach(listener => listener()); };
export const draftStore = {
  set: (values: Weights | null) => publish({ ...state, values }),
  check: (checked: DraftState['checked']) => publish({ ...state, checked }),
  reset: () => publish({ values: null, checked: null }),
};
export const useDraft = () => useSyncExternalStore(callback => { listeners.add(callback); return () => { listeners.delete(callback); }; }, () => state);
