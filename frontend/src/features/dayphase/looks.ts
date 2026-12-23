import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useMemo, useSyncExternalStore } from 'react';
import { api } from '@/lib/api';
import { isObject } from '@/lib/json';
import type { DayPerson } from './people';

/**
 * How a person is drawn on the day bar. It belongs to the household (#309): the
 * server keeps it, so every device shows the same figure. It never changes a
 * contract. What a browser still holds from before is offered once for takeover.
 */
export interface Look { name?: string; figure?: number; colour?: number; image?: string }
export interface StoredLook extends Look { id: string; version: number }
export const LOOKS_KEY = 'prisma.people.v1';
/** Set once you decided what happens with the choices of this browser. */
export const DECIDED_KEY = 'prisma.people.v1.decided';
export const IMAGE_LIMIT = 200_000;
const IMAGE = /^data:image\/(png|svg\+xml);base64,[A-Za-z0-9+/=]+$/;
const index = (value: unknown) => typeof value === 'number' && Number.isInteger(value) && value >= 0 ? value : undefined;

export function parseLooks(raw: string | null): Record<string, Look> {
  try {
    const value: unknown = JSON.parse(raw ?? '{}');
    if (!isObject(value)) return {};
    return Object.fromEntries(Object.entries(value).filter(([, look]) => isObject(look)).map(([id, item]) => {
      const look = item as Record<string, unknown>;
      const name = typeof look.name === 'string' ? look.name.trim().slice(0, 40) : '';
      const image = typeof look.image === 'string' && look.image.length <= IMAGE_LIMIT * 2 && IMAGE.test(look.image) ? look.image : undefined;
      return [id, { ...(name && { name }), ...(index(look.figure) !== undefined && { figure: index(look.figure) }), ...(index(look.colour) !== undefined && { colour: index(look.colour) }), ...(image && { image }) }];
    }));
  } catch { return {}; }
}

const listeners = new Set<() => void>();
let raw: string | null = null;
let parsed: Record<string, Look> = {};
const NONE: Record<string, Look> = {};
/** The choices this browser made before persons moved to the server; empty once you decided. */
function ownChoices(): Record<string, Look> {
  let next: string | null = null;
  try { next = localStorage.getItem(DECIDED_KEY) ? null : localStorage.getItem(LOOKS_KEY); } catch { return NONE; }
  if (next !== raw) { raw = next; parsed = parseLooks(next); }
  return parsed;
}
/** Keeps the old entry where it is; it is only no longer used. */
export function decideOwnChoices() {
  try { localStorage.setItem(DECIDED_KEY, '1'); } catch { /* without storage there was nothing to offer */ }
  listeners.forEach(listener => listener());
}
const useOwnChoices = () => useSyncExternalStore(listener => { listeners.add(listener); return () => { listeners.delete(listener); }; }, ownChoices);

const LOOKS_QUERY = ['people', 'looks'] as const;
const lookOf = ({ name, figure, colour, image }: Look): Look => ({ ...(name && { name }), ...(figure !== undefined && { figure }), ...(colour !== undefined && { colour }), ...(image && { image }) });

/** What is drawn: the household's choice, and before your decision this browser's for the rest. */
export function useLooks() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: LOOKS_QUERY, queryFn: () => api<{ items?: StoredLook[] }>('people/looks'), refetchInterval: 300_000 });
  const own = useOwnChoices();
  const stored = useMemo(() => Object.fromEntries((query.data?.items ?? []).map(item => [item.id, item])), [query.data]);
  const looks = useMemo<Record<string, Look>>(() => ({ ...own, ...Object.fromEntries(Object.entries(stored).map(([id, item]) => [id, lookOf(item)])) }), [own, stored]);
  /** Writes on top of the version you saw; another device's change in between is refused. */
  const save = useCallback(async (id: string, look: Look) => {
    try { await api('people/looks', { method: 'PUT', body: { id, expected_version: stored[id]?.version ?? 0, ...lookOf(look) } }); }
    finally { await client.invalidateQueries({ queryKey: LOOKS_QUERY }); }
  }, [client, stored]);
  return { looks, stored, own, loading: query.isPending, failed: query.isError, save };
}

export const withLooks = (people: DayPerson[], looks: Record<string, Look>): DayPerson[] => people.map(person => ({ ...person, ...looks[person.id] }));
