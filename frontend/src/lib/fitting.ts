import { useCallback, useLayoutEffect, useRef, useState } from 'react';

/** Which entries of a row stay visible. The first entry of `order` is the most important one. */
export function fitting(widths: Record<string, number>, order: string[], available: number, more: number, gap: number): Set<string> {
  const total = order.reduce((sum, id) => sum + (widths[id] ?? 0), 0) + gap * Math.max(0, order.length - 1);
  if (total <= available) return new Set(order);
  const shown = new Set<string>();
  let used = more;
  for (const id of order) {
    const width = (widths[id] ?? 0) + gap;
    // The active entry always stays visible, even in a very narrow frame.
    if (shown.size > 0 && used + width > available) break;
    shown.add(id);
    used += width;
  }
  return shown;
}

/**
 * Measures a hidden twin of the row, so the choice depends only on the real text
 * widths and the room, never on what is currently shown.
 */
export function useFittingEntries(order: string[], gap: number) {
  const box = useRef<HTMLDivElement>(null);
  const twin = useRef<HTMLDivElement>(null);
  const key = order.join('|');
  const [shown, setShown] = useState<Set<string>>(() => new Set(order));
  const measure = useCallback(() => {
    const ids = key.split('|');
    const available = box.current?.clientWidth ?? 0;
    const elements = [...(twin.current?.children ?? [])] as HTMLElement[];
    const widths = Object.fromEntries(elements.map(element => [element.dataset.entry ?? '', element.offsetWidth]));
    const next = !available || Object.values(widths).every(width => width === 0) ? new Set(ids) : fitting(widths, ids, available, widths.more ?? 0, gap);
    setShown(current => current.size === next.size && [...next].every(id => current.has(id)) ? current : next);
  }, [key, gap]);
  useLayoutEffect(() => {
    measure();
    if (typeof ResizeObserver === 'undefined' || !box.current) return;
    const observer = new ResizeObserver(measure);
    observer.observe(box.current);
    if (twin.current) observer.observe(twin.current);
    return () => observer.disconnect();
  }, [measure]);
  return { box, twin, shown };
}
