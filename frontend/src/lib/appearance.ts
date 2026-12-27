import { useSyncExternalStore } from 'react';
import { parseWorld, tokensOf, type ColourWorld } from './colours';

/** Which colours apply is chosen per device and lives in the browser. Own colour worlds themselves are kept in Prisma. */
export type Palette = 'poppy' | 'graphit' | `own:${string}`;
export type Mode = 'system' | 'light' | 'dark';
export interface Appearance { palette: Palette; mode: Mode; calm?: boolean }

export const APPEARANCE_KEY = 'prisma.appearance.v1';
/** A copy of the chosen own world, so that the first picture already has its colours. */
export const WORLD_KEY = 'prisma.colours.v1';
export const DEFAULT_APPEARANCE: Appearance = { palette: 'poppy', mode: 'system' };
export const PALETTES = ['poppy', 'graphit'] as const;
const modes: Mode[] = ['system', 'light', 'dark'];
export const ownPalette = (id: string): Palette => `own:${id}`;
export const worldId = (palette: Palette): string | null => palette.startsWith('own:') ? palette.slice(4) : null;
const known = (value: unknown): value is Palette => typeof value === 'string' && ((PALETTES as readonly string[]).includes(value) || /^own:[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/.test(value));

export function parseAppearance(raw: string | null): Appearance {
  try {
    const value = JSON.parse(raw ?? 'null') as Partial<Appearance> | null;
    return {
      palette: known(value?.palette) ? value!.palette! : DEFAULT_APPEARANCE.palette,
      mode: modes.includes(value?.mode as Mode) ? value!.mode! : DEFAULT_APPEARANCE.mode,
      ...(value?.calm === true && { calm: true }),
    };
  } catch { return DEFAULT_APPEARANCE; }
}

function load(): Appearance {
  try { return parseAppearance(localStorage.getItem(APPEARANCE_KEY)); } catch { return DEFAULT_APPEARANCE; }
}
function loadWorld(): ColourWorld | null {
  try { return parseWorld(JSON.parse(localStorage.getItem(WORLD_KEY) ?? 'null')); } catch { return null; }
}
const keep = (key: string, value: string | null) => { try { if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value); } catch { /* a blocked store keeps the choice until reload */ } };

const listeners = new Set<() => void>();
let current: Appearance = DEFAULT_APPEARANCE;
let world: ColourWorld | null = null;

const dark = () => typeof window.matchMedia === 'function' && window.matchMedia('(prefers-color-scheme: dark)').matches;
export const resolvedMode = (appearance: Appearance): 'light' | 'dark' => appearance.mode === 'system' ? (dark() ? 'dark' : 'light') : appearance.mode;

const own: string[] = [];
export function applyAppearance(appearance: Appearance, root: HTMLElement = document.documentElement) {
  const mode = resolvedMode(appearance); const id = worldId(appearance.palette); const chosen = id && world?.id === id ? world : null;
  for (const name of own.splice(0)) root.style.removeProperty(name);
  // The shipped colours stand below an own world, so a missing token never leaves the page without one.
  root.dataset.palette = chosen || id ? 'poppy' : appearance.palette;
  root.dataset.mode = mode;
  if (chosen) for (const [name, value] of Object.entries(tokensOf(chosen[mode], mode))) { root.style.setProperty(`--${name}`, value); own.push(`--${name}`); }
  if (appearance.calm) root.dataset.motion = 'reduced'; else delete root.dataset.motion;
}

const changed = () => { applyAppearance(current); listeners.forEach(listener => listener()); };
export function setAppearance(next: Partial<Appearance>) {
  current = { ...current, ...next };
  keep(APPEARANCE_KEY, JSON.stringify(current));
  changed();
}
/** Chooses an own world for this device. */
export function chooseWorld(next: ColourWorld) {
  world = next; keep(WORLD_KEY, JSON.stringify(next)); setAppearance({ palette: ownPalette(next.id) });
}
/** What Prisma has stored for the chosen world: new colours count at once, a deleted world gives way to the default. */
export function followWorlds(stored: ColourWorld[]) {
  const id = worldId(current.palette); if (!id) return;
  const found = stored.find(item => item.id === id);
  if (!found) { world = null; keep(WORLD_KEY, null); setAppearance({ palette: DEFAULT_APPEARANCE.palette }); }
  else if (JSON.stringify(found) !== JSON.stringify(world)) { world = found; keep(WORLD_KEY, JSON.stringify(found)); changed(); }
}

/** Another window of the same origin (Kaleido uses the same two keys) changed the look. */
function stored(event: StorageEvent) {
  if (event.key !== null && event.key !== APPEARANCE_KEY && event.key !== WORLD_KEY) return;
  current = load(); world = loadWorld(); changed();
}

/** Called once before the first render so the page never flashes the wrong mode. */
export function initAppearance() {
  current = load(); world = loadWorld();
  applyAppearance(current);
  window.addEventListener('storage', stored);
  if (typeof window.matchMedia === 'function') {
    const query = window.matchMedia('(prefers-color-scheme: dark)');
    query.addEventListener?.('change', () => { if (current.mode === 'system') changed(); });
  }
}

export function useAppearance(): Appearance & { resolved: 'light' | 'dark' } {
  const value = useSyncExternalStore(
    listener => { listeners.add(listener); return () => { listeners.delete(listener); }; },
    () => current,
  );
  return { ...value, resolved: resolvedMode(value) };
}
