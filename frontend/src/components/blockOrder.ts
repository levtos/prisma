import { useCallback, useContext, useMemo, useState } from 'react';
import { Installation, layoutKey } from './PanelLayout';

/** Order and width of the independent blocks of a page, kept in this browser. */
export type Width = 'half' | 'full';
export interface Arrangement { order: string[]; width: Record<string, Width> }

/**
 * Reads the address and format of the former panel layout, so an arrangement
 * made before 2.0 stays. Old entries stored width 3 for every untouched panel;
 * without the marker `v: 2` it therefore means "not chosen".
 */
export function readArrangement(raw: unknown, ids: string[]): Arrangement {
  const data = raw && typeof raw === 'object' ? raw as { order?: unknown; spans?: Record<string, unknown>; v?: unknown } : {};
  const known = Array.isArray(data.order) ? [...new Set(data.order.filter((id): id is string => typeof id === 'string' && ids.includes(id)))] : [];
  const order = [...known];
  // A block the stored order does not know yet goes behind its usual predecessor.
  ids.forEach((id, index) => { if (!order.includes(id)) { const before = ids.slice(0, index).reverse().find(item => order.includes(item)); order.splice(before ? order.indexOf(before) + 1 : 0, 0, id); } });
  return { order, width: Object.fromEntries(ids.map(id => [id, data.spans?.[id] === 3 && data.v === 2 ? 'full' : 'half'])) };
}
export const storedArrangement = ({ order, width }: Arrangement) => ({ v: 2, order, spans: Object.fromEntries(Object.entries(width).map(([id, value]) => [id, value === 'full' ? 3 : 1])) });

/** Full blocks stand alone; the half ones between them share two columns, read column by column. */
export function columns({ order, width }: Arrangement): (string | [string[], string[]])[] {
  const result: (string | [string[], string[]])[] = []; let halves: string[] = [];
  const flush = () => { if (!halves.length) return; const left = Math.max(1, Math.floor(halves.length / 2)); result.push([halves.slice(0, left), halves.slice(left)]); halves = []; };
  for (const id of order) if (width[id] === 'full') { flush(); result.push(id); } else halves.push(id);
  flush();
  return result;
}

export function useArrangement(view: string, ids: string[]) {
  const key = layoutKey(useContext(Installation), view);
  const [version, setVersion] = useState(0); const list = ids.join(' ');
  const arrangement = useMemo(() => {
    void version; let raw: unknown = null;
    try { raw = key ? JSON.parse(localStorage.getItem(key) ?? 'null') : null; } catch { /* unreadable: standard */ }
    return readArrangement(raw, list.split(' '));
  }, [key, list, version]);
  const save = useCallback((next: Arrangement | null) => {
    if (!key) return;
    try { if (next) localStorage.setItem(key, JSON.stringify(storedArrangement(next))); else localStorage.removeItem(key); } catch { /* private mode: nothing to keep */ }
    setVersion(value => value + 1);
  }, [key]);
  return { arrangement, save };
}
