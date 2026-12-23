import { useSyncExternalStore } from 'react';

/** Only display preferences live in the browser (never configuration or secrets). */
export type Palette = 'poppy' | 'graphit';
export type Mode = 'system' | 'light' | 'dark';
export interface Appearance { palette: Palette; mode: Mode; calm?: boolean }

export const APPEARANCE_KEY = 'prisma.appearance.v1';
export const DEFAULT_APPEARANCE: Appearance = { palette: 'poppy', mode: 'system' };
const palettes: Palette[] = ['poppy', 'graphit'];
const modes: Mode[] = ['system', 'light', 'dark'];

export function parseAppearance(raw: string | null): Appearance {
  try {
    const value = JSON.parse(raw ?? 'null') as Partial<Appearance> | null;
    return {
      palette: palettes.includes(value?.palette as Palette) ? value!.palette! : DEFAULT_APPEARANCE.palette,
      mode: modes.includes(value?.mode as Mode) ? value!.mode! : DEFAULT_APPEARANCE.mode,
      ...(value?.calm === true && { calm: true }),
    };
  } catch { return DEFAULT_APPEARANCE; }
}

function load(): Appearance {
  try { return parseAppearance(localStorage.getItem(APPEARANCE_KEY)); } catch { return DEFAULT_APPEARANCE; }
}

const listeners = new Set<() => void>();
let current: Appearance = DEFAULT_APPEARANCE;

const dark = () => typeof window.matchMedia === 'function' && window.matchMedia('(prefers-color-scheme: dark)').matches;
export const resolvedMode = (appearance: Appearance): 'light' | 'dark' => appearance.mode === 'system' ? (dark() ? 'dark' : 'light') : appearance.mode;

export function applyAppearance(appearance: Appearance, root: HTMLElement = document.documentElement) {
  root.dataset.palette = appearance.palette;
  root.dataset.mode = resolvedMode(appearance);
  if (appearance.calm) root.dataset.motion = 'reduced'; else delete root.dataset.motion;
}

export function setAppearance(next: Partial<Appearance>) {
  current = { ...current, ...next };
  try { localStorage.setItem(APPEARANCE_KEY, JSON.stringify(current)); } catch { /* a blocked store keeps the choice until reload */ }
  applyAppearance(current);
  listeners.forEach(listener => listener());
}

/** Called once before the first render so the page never flashes the wrong mode. */
export function initAppearance() {
  current = load();
  applyAppearance(current);
  if (typeof window.matchMedia === 'function') {
    const query = window.matchMedia('(prefers-color-scheme: dark)');
    query.addEventListener?.('change', () => { if (current.mode === 'system') { applyAppearance(current); listeners.forEach(listener => listener()); } });
  }
}

export function useAppearance(): Appearance & { resolved: 'light' | 'dark' } {
  const value = useSyncExternalStore(
    listener => { listeners.add(listener); return () => { listeners.delete(listener); }; },
    () => current,
  );
  return { ...value, resolved: resolvedMode(value) };
}
