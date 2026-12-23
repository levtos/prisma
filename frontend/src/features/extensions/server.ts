import { useQuery } from '@tanstack/react-query';
import { t } from '@/i18n';
import { ApiError, describeError } from '@/lib/api';
import { extensions } from '@/features/changes/library';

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
export interface Version { id: string; version: number; name: string; kind?: string; category?: string; digest: string; target: unknown; uses: number; mark?: boolean; protected?: boolean; description?: string; example?: string | null }
export interface Overview {
  revision: number;
  versions: Version[];
  library: { tools: { target?: string; id?: string; name: string; version: number; category?: string; description?: string; example?: string | null }[]; recipes: { id: string; name: string; version: number; description?: string; example?: string | null }[] };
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
export function accessName(name: string): string {
  return name === 'cli' ? t('ux.access.name.cli') : name === 'mcp' ? t('ux.access.name.mcp') : t('ux.access.name.you');
}

/** The server says in a whole German sentence why it refused; show exactly that. */
export function refusalText(error: unknown): string {
  return (error instanceof ApiError && error.issues[0]?.message) || describeError(error);
}

/** The answer of a blueprint as its own sentence. */
export function answerText(form: Form, result: Result | null | undefined): string {
  if (!result) return t('extensions.none');
  if (result.status !== 'valid') return form.text.unavailable || t('extensions.none');
  return form.text.diagnosis.replace(/\{([a-z0-9_]+)\}/g, (_, key: string) => valueText(result[key]));
}
const UNIT_WORDS: Record<string, string> = { s: 'ux.ai.unit.seconds', min: 'ux.ai.unit.minutes', h: 'ux.ai.unit.hours', lx: 'ux.ai.unit.lux' };
/** A stored value as a person says it: "Ja", "15 Minuten", "18 °C". */
export function valueText(value: unknown, unit?: string | null): string {
  if (typeof value === 'boolean') return t(value ? 'ux.decide.yes' : 'ux.decide.no');
  const text = typeof value === 'number' ? value.toLocaleString('de-DE') : typeof value === 'string' && value ? value : '–';
  return unit ? `${text} ${UNIT_WORDS[unit] ? t(UNIT_WORDS[unit]) : unit}` : text;
}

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
