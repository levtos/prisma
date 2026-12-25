/**
 * Long lists by room (#309): one block per room, then what has no room by topic.
 * A short list stays whole, and single rows are gathered instead of each
 * getting a heading of its own.
 */
export const SHORT_LIST = 8;

export function byPlace<T>(items: T[], room: (item: T) => string, topic: (item: T) => string, names: { all: string; rest: string }): [string, T[]][] {
  if (!items.length) return [];
  const whole: [string, T[]][] = [[names.all, items]];
  if (items.length < SHORT_LIST) return whole;
  const blocks = [...collect(items.filter(item => room(item)), room), ...collect(items.filter(item => !room(item)), topic)]
    .filter(([, list]) => list.length > 1);
  if (!blocks.length) return whole;
  const placed = new Set(blocks.flatMap(([, list]) => list));
  const loose = items.filter(item => !placed.has(item));
  return loose.length ? [...blocks, [names.rest, loose]] : blocks;
}

/** Blocks by name, each keeping the order of the list. */
export function collect<T>(items: T[], name: (item: T) => string): [string, T[]][] {
  const found = new Map<string, T[]>();
  for (const item of items) found.set(name(item), [...found.get(name(item)) ?? [], item]);
  return [...found.entries()].sort((a, b) => a[0].localeCompare(b[0], 'de'));
}

/** Two columns of about the same length. Every block goes to the shorter one, in reading order; a new value in a row changes nothing. */
export function inColumns<T>(blocks: [string, T[]][]): [[string, T[]][], [string, T[]][]] {
  const columns: [[string, T[]][], [string, T[]][]] = [[], []]; const height = [0, 0];
  for (const block of blocks) { const at = height[1]! < height[0]! ? 1 : 0; columns[at].push(block); height[at]! += block[1].length + 1; }
  return columns;
}
