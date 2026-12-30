import { readFileSync } from 'node:fs';
import { beforeEach, describe, expect, it } from 'vitest';
import { APPEARANCE_KEY, applyAppearance, DEFAULT_APPEARANCE, parseAppearance, resolvedMode, setAppearance } from './appearance';

const css = readFileSync('src/tokens.css', 'utf8');
const blocks = [...css.matchAll(/:root\[data-palette='(\w+)'\]\[data-mode='(\w+)'\]\s*\{([^}]*)\}/g)];
const sets = Object.fromEntries(blocks.map(([, palette, mode, body]) => [`${palette}/${mode}`, Object.fromEntries([...body!.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})/g)].map(match => [match[1]!, match[2]!]))]));

function luminance(hex: string) {
  const [r, g, b] = [1, 3, 5].map(index => parseInt(hex.slice(index, index + 2), 16) / 255).map(value => value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const contrast = (a: string, b: string) => { const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p) as [number, number]; return (x + 0.05) / (y + 0.05); };

describe('design tokens', () => {
  it('defines poppy and graphit in light and dark with the same token names', () => {
    expect(Object.keys(sets).sort()).toEqual(['graphit/dark', 'graphit/light', 'poppy/dark', 'poppy/light']);
    const names = Object.keys(sets['poppy/dark']!).sort();
    expect(names.length).toBeGreaterThan(15);
    for (const [name, set] of Object.entries(sets)) expect(Object.keys(set).sort(), name).toEqual(names);
  });
  it.each(Object.keys(sets))('keeps text, controls and status readable in %s (WCAG AA)', name => {
    const t = sets[name]!;
    for (const surface of ['background', 'surface', 'sunken']) {
      expect(contrast(t.foreground!, t[surface]!), `foreground on ${surface}`).toBeGreaterThanOrEqual(7);
      expect(contrast(t['muted-foreground']!, t[surface]!), `muted on ${surface}`).toBeGreaterThanOrEqual(4.5);
      expect(contrast(t.faint!, t[surface]!), `faint on ${surface}`).toBeGreaterThanOrEqual(4.5);
      for (const status of ['success-text', 'warning-text', 'error-text', 'primary-text', 'accent-text']) expect(contrast(t[status]!, t[surface]!), `${status} on ${surface}`).toBeGreaterThanOrEqual(4.5);
    }
    expect(contrast(t['primary-foreground']!, t.button!), 'text on primary button').toBeGreaterThanOrEqual(4.5);
    expect(contrast(t['accent-text']!, t.background!), 'focus ring').toBeGreaterThanOrEqual(3);
    expect(contrast(t['border-strong']!, t.surface!), 'control border').toBeGreaterThanOrEqual(3);
  });
});

describe('appearance preference', () => {
  beforeEach(() => { localStorage.clear(); delete document.documentElement.dataset.mode; delete document.documentElement.dataset.palette; });
  it('falls back to the default for unknown or damaged storage', () => {
    expect(parseAppearance(null)).toEqual(DEFAULT_APPEARANCE);
    expect(parseAppearance('{broken')).toEqual(DEFAULT_APPEARANCE);
    expect(parseAppearance(JSON.stringify({ palette: 'neon', mode: 'sepia' }))).toEqual(DEFAULT_APPEARANCE);
    expect(parseAppearance(JSON.stringify({ palette: 'graphit', mode: 'dark' }))).toEqual({ palette: 'graphit', mode: 'dark' });
  });
  it('applies the choice to the document and keeps only the display values', () => {
    setAppearance({ palette: 'graphit', mode: 'dark' });
    expect(document.documentElement.dataset.palette).toBe('graphit');
    expect(document.documentElement.dataset.mode).toBe('dark');
    expect(JSON.parse(localStorage.getItem(APPEARANCE_KEY)!)).toEqual({ palette: 'graphit', mode: 'dark' });
    setAppearance({ mode: 'light' });
    expect(document.documentElement.dataset.mode).toBe('light');
    expect(resolvedMode({ palette: 'poppy', mode: 'system' })).toBe('light');
    applyAppearance(DEFAULT_APPEARANCE);
    expect(document.documentElement.dataset.palette).toBe('poppy');
  });
});
