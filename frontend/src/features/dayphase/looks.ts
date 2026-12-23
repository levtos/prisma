import { useSyncExternalStore } from 'react';
import { isObject } from '@/lib/json';
import type { DayPerson } from './people';

/**
 * How a person is drawn on the day bar. A display choice like colours and
 * light or dark: it stays in this browser and never changes a contract.
 */
export interface Look { name?: string; figure?: number; colour?: number; image?: string }
export const LOOKS_KEY = 'prisma.people.v1';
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
/** Reads the store on every look, so another tab's choice shows without a reload. */
function current(): Record<string, Look> {
  let next: string | null = null;
  try { next = localStorage.getItem(LOOKS_KEY); } catch { return parsed; }
  if (next !== raw) { raw = next; parsed = parseLooks(next); }
  return parsed;
}

export function setLook(id: string, look: Look): boolean {
  try { localStorage.setItem(LOOKS_KEY, JSON.stringify({ ...current(), [id]: look })); } catch { return false; }
  listeners.forEach(listener => listener());
  return true;
}

export const useLooks = () => useSyncExternalStore(listener => { listeners.add(listener); return () => { listeners.delete(listener); }; }, current);

export const withLooks = (people: DayPerson[], looks: Record<string, Look>): DayPerson[] => people.map(person => ({ ...person, ...looks[person.id] }));
