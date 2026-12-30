import { readFileSync } from 'node:fs';
import { beforeEach, describe, expect, it } from 'vitest';
import { APPEARANCE_KEY, chooseWorld, followWorlds, initAppearance, parseAppearance, setAppearance } from './appearance';
import { contrast, madeReadable, parseWorld, previewStyle, READABLE, SHIPPED, tokensOf, unreadable, type ColourWorld, type Shades } from './colours';

const css = readFileSync('src/tokens.css', 'utf8');
const forest: ColourWorld = { id: 'forest', name: 'Wald', light: { ...SHIPPED.poppy.light, background: '#eef5ee', accent: '#1f6b3a' }, dark: { ...SHIPPED.poppy.dark, background: '#0e1a12', accent: '#8fe0a8' } };
const root = document.documentElement; const token = (name: string) => root.style.getPropertyValue(`--${name}`);

describe('own colour worlds (#346)', () => {
  beforeEach(() => { localStorage.clear(); initAppearance(); });

  it('starts from the colours the shipped worlds really have and fills every token', () => {
    const names: Record<string, keyof Shades> = { background: 'background', surface: 'surface', foreground: 'text', primary: 'primary', accent: 'accent', success: 'good', warning: 'warn', error: 'bad' };
    for (const [, palette, mode, body] of css.matchAll(/:root\[data-palette='(\w+)'\]\[data-mode='(\w+)'\]\s*\{([^}]*)\}/g)) {
      const values = Object.fromEntries([...body!.matchAll(/--([\w-]+):\s*([^;]+)/g)].map(match => [match[1], match[2]])); const shades = SHIPPED[palette as 'poppy'][mode as 'light'];
      for (const [name, shade] of Object.entries(names)) expect(shades[shade], `${palette}/${mode} ${name}`).toBe(values[name]);
      expect(Object.keys(tokensOf(shades, mode as 'light')).sort()).toEqual(Object.keys(values).sort()); expect(unreadable(shades)).toEqual([]);
    }
  });
  it('keeps quiet text, borders and buttons readable for any readable choice', () => {
    for (const shades of [forest.light, forest.dark, madeReadable({ ...forest.light, background: '#808080', surface: '#777777' })]) {
      const tokens = tokensOf(shades, 'light');
      for (const on of ['background', 'surface']) expect(contrast(tokens['muted-foreground']!, tokens[on]!)).toBeGreaterThanOrEqual(READABLE);
      expect(contrast(tokens['primary-foreground']!, tokens.button!)).toBeGreaterThanOrEqual(READABLE); expect(contrast(tokens['border-strong']!, tokens.surface!)).toBeGreaterThanOrEqual(3);
    }
  });
  it('says what cannot be read and finds the nearest colours that can', () => {
    const pale: Shades = { ...SHIPPED.poppy.light, text: '#dddddd', warn: '#c7c3ff' };
    expect(unreadable(pale)).toMatchObject([{ shade: 'text', on: 'background', darker: true, lost: true }, { shade: 'warn', darker: true, lost: false }]);
    const fixed = madeReadable(pale); expect(unreadable(fixed)).toEqual([]); expect([fixed.background, fixed.surface, fixed.accent]).toEqual([pale.background, pale.surface, pale.accent]);
    // Black beside white: no text can be read on both, so the surface gives way.
    expect(unreadable(madeReadable({ ...pale, background: '#000000', surface: '#ffffff' }))).toEqual([]);
    for (let grey = 0; grey < 256; grey += 15) { const tone = `#${grey.toString(16).padStart(2, '0').repeat(3)}`; expect(unreadable(madeReadable({ ...pale, background: tone, surface: tone })), tone).toEqual([]); }
  });
  it('applies the choice on this device, follows a change and gives way when it is deleted', () => {
    setAppearance({ mode: 'light' }); chooseWorld(forest);
    expect(token('background')).toBe('#eef5ee'); expect(parseAppearance(localStorage.getItem(APPEARANCE_KEY)).palette).toBe('own:forest');
    // The next start has the colours before Prisma answers.
    root.removeAttribute('style'); initAppearance(); expect(token('accent')).toBe('#1f6b3a');
    followWorlds([{ ...forest, light: { ...forest.light, accent: '#7a1f1f' } }]); expect(token('accent')).toBe('#7a1f1f');
    setAppearance({ palette: 'graphit' }); expect(token('primary')).toBe(''); expect(root.dataset.palette).toBe('graphit');
    chooseWorld(forest); followWorlds([]); expect(root.dataset.palette).toBe('poppy'); expect(token('background')).toBe(''); expect(parseAppearance(localStorage.getItem(APPEARANCE_KEY)).palette).toBe('poppy');
  });
  it('never applies a damaged copy', () => {
    expect(parseWorld({ ...forest, light: { ...forest.light, text: 'url(x)' } })).toBeNull(); expect(parseWorld(forest)).toEqual(forest);
    expect(previewStyle(forest.dark, 'dark')).toMatchObject({ '--color-canvas': '#0e1a12', '--color-button': '#8fe0a8', colorScheme: 'dark' });
  });
});

describe('one stored look for every window of this origin', () => {
  beforeEach(() => { localStorage.clear(); initAppearance(); });
  const other = (key: string, value: unknown) => { localStorage.setItem(key, JSON.stringify(value)); window.dispatchEvent(new StorageEvent('storage', { key })); };

  it('takes over at once what another window stored', () => {
    other(APPEARANCE_KEY, { palette: 'graphit', mode: 'dark', calm: true });
    const root = document.documentElement;
    expect([root.dataset.palette, root.dataset.mode, root.dataset.motion]).toEqual(['graphit', 'dark', 'reduced']);
  });
  it('ignores keys that have nothing to do with the look', () => {
    const before = document.documentElement.dataset.mode;
    localStorage.setItem(APPEARANCE_KEY, JSON.stringify({ mode: before === 'dark' ? 'light' : 'dark' }));
    window.dispatchEvent(new StorageEvent('storage', { key: 'something.else' }));
    expect(document.documentElement.dataset.mode).toBe(before);
  });
});
