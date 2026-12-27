import { formatMeasurement } from '@/lib/format';
import { useQuery } from '@tanstack/react-query';
import { t } from '@/i18n';
import { ApiError, describeError } from '@/lib/api';
import { extensions } from '@/features/changes/library';
import { whenLabel } from '@/lib/when';

/** What the extension management answers, as far as the pages of package 6 read it. */
export type Result = Record<string, unknown>;
export interface Spec { label: string; help: string; minimum?: number; maximum?: number; default?: number; unit?: string; type?: string; required?: boolean }
export interface Form { text: { name: string; help: string; diagnosis: string; unavailable: string }; inputs: Record<string, Spec>; outputs: Record<string, Spec>; settings: Record<string, Spec> }
export interface History { compared?: number; changed?: number; complete?: boolean }
export interface Change { before: Result | null; after: Result | null; history?: History | null }
export interface Effects {
  affected: string[];
  selected?: string[];
  issues: { contract: string; code: string }[];
  protected_change: boolean;
  protection?: { code: string; contract: string | null }[];
  readers?: Record<string, unknown[]>;
  /** Tools built from this one, with what stops them on the new version. */
  tools?: { target: string; name?: string; issue: string | null }[];
}
export interface Plan {
  plan_id?: string;
  plan_digest?: string;
  target: string;
  verdict: 'green' | 'incomplete' | 'failed';
  effects: Effects;
  comparison: Record<string, Change>;
  cases: string[];
  form: Form;
  names?: Record<string, string>;
  remove?: string[];
}
/** A decision that waits for the person. It stays until it is accepted, rejected or withdrawn. */
export interface Card extends Plan {
  pending_id: string;
  display_revision: number;
  origin: string;
  locked: boolean;
  at: string;
  reason: string;
  retry_at?: string | null;
  failure?: { code: string; message: string } | null;
  changes?: unknown[] | null;
}
export interface Budget { limit: number; used: number; next_at: string | null }
export type Mode = 'off' | 'read' | 'prepare' | 'switch';
export interface Access { name: string; mode: Mode; issued: boolean; issued_at: string | null; overlap_until: string | null }
export interface FileSummary {
  target?: unknown;
  name: string;
  uses?: number;
  description?: string;
  help?: string;
  inputs?: string[];
  outputs?: string[];
  example?: string | null;
}
export interface Version extends FileSummary { id: string; version: number; kind?: string; category?: string; digest: string; uses: number; mark?: boolean; protected?: boolean }
export interface Overview {
  revision: number;
  versions: Version[];
  library: { tools: (FileSummary & { version: number; category?: string })[]; recipes: (FileSummary & { id: string; version: number })[] };
  contracts: { id: string; name: string; version: number; target: string; tools?: string[]; protected?: boolean }[];
  sources: { ref: string; name: string; type?: string; unit?: string | null }[];
  drafts: { draft_id: string; edit_no: number; name: string; version: number | null }[];
  pending: Card[];
  budget: Budget;
  access?: Access[];
  marks?: string[];
}

export const EXTENSIONS_KEY = ['extensions'] as const;
export const useOverview = (enabled = true) => useQuery({ queryKey: ['extensions', 'list'], queryFn: () => extensions<Overview>('list'), retry: false, enabled });

/** Keys are fixed by the server; people never see their technical names. */
/** Prepared by an AI access and not by yourself. */
export const byAccess = (name: string): boolean => name === 'cli' || name === 'mcp';
export function accessName(name: string): string {
  return name === 'cli' ? t('ux.access.name.cli') : name === 'mcp' ? t('ux.access.name.mcp') : t('ux.access.name.you');
}

/** The server says in a whole German sentence why it refused; show exactly that. */
export function refusalText(error: unknown): string {
  return (error instanceof ApiError && error.issues[0]?.message) || describeError(error);
}

/** Where the server stopped in a file, in the words of the file: a line, or the way to a place. */
export function refusalPlace(error: unknown): string | null {
  const path = error instanceof ApiError ? error.issues[0]?.path : undefined;
  if (!path) return null;
  const line = /^line\.(\d+)$/.exec(path);
  return line ? t('ux.tools.text.line', { line: line[1] }) : t('ux.tools.text.place', { place: path.split('.').join(' › ') });
}

/** The answer of a blueprint as its own sentence. */
export function answerText(form: Form, result: Result | null | undefined): string {
  if (!result) return t('extensions.none');
  if (result.status !== 'valid') return form.text.unavailable || t('extensions.none');
  return form.text.diagnosis.replace(/\{([a-z0-9_]+)\}/g, (_, key: string) => shownValue(result[key], Date.now()));
}
const UNIT_WORDS: Record<string, string> = { s: 'ux.ai.unit.seconds', min: 'ux.ai.unit.minutes', h: 'ux.ai.unit.hours' };
/** A stored value as a person says it: "Ja", "15 Minuten", "18 °C". */
export function valueText(value: unknown, unit?: string | null): string {
  if (typeof value === 'boolean') return t(value ? 'ux.decide.yes' : 'ux.decide.no');
  const text = typeof value === 'number' ? value.toLocaleString('de-DE') : typeof value === 'string' && value ? value : '–';
  return unit ? `${text} ${UNIT_WORDS[unit] ? t(UNIT_WORDS[unit]) : unit}` : text;
}

const INSTANT = /^\d{4}-\d\d-\d\dT\d\d:\d\d/;
/** Any value in words: moments as a clock shows them, big ones by their size. */
export function shownValue(value: unknown, now: number, unit?: string | null): string {
  if (typeof value === 'string' && INSTANT.test(value)) return whenLabel(value, now);
  if (typeof value === 'number' && !(unit && UNIT_WORDS[unit])) return formatMeasurement(value, unit ?? undefined);
  if (Array.isArray(value)) return entryCount(value.length);
  if (typeof value === 'object' && value !== null) {
    const fields = value as Record<string, unknown>;
    if (typeof fields.entries === 'number' && Object.keys(fields).length === 1) return entryCount(fields.entries);
    const parts = Object.entries(fields).filter(([, part]) => part !== null && typeof part !== 'object');
    return parts.length ? parts.slice(0, 4).map(([name, part]) => t('ux.tools.usable.pair', { name, value: shownValue(part, now) })).join(', ') : entryCount(Object.keys(fields).length);
  }
  return valueText(value, unit);
}
const entryCount = (count: number) => t(count === 1 ? 'ux.tools.usable.entriesOne' : 'ux.tools.usable.entries', { count });

export type CardKind = 'locked' | 'failed' | 'gaps' | 'protected' | 'limit' | 'ready';
export function cardKind(card: Card, budget: Budget | undefined): CardKind {
  if (card.locked) return 'locked';
  if (card.failure || card.verdict === 'failed') return 'failed';
  if (card.verdict === 'incomplete') return 'gaps';
  if (card.effects.protected_change) return 'protected';
  return card.retry_at && budget?.next_at ? 'limit' : 'ready';
}
/** Whether the access could switch this itself right now, so the person knows it may happen without them. */
export function selfSwitching(card: Card, overview: Overview): boolean {
  return cardKind(card, overview.budget) === 'ready' && !overview.budget.next_at && overview.access?.find(row => row.name === card.origin)?.mode === 'switch';
}
/** Contract names a card speaks about; a contract that does not exist yet has none. */
export const cardNames = (card: Plan): string[] => Object.keys(card.comparison).map(id => card.names?.[id] ?? t('ux.decide.newContract'));
