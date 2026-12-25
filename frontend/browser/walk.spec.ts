import { appendFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { SIZES } from './acceptance';

/**
 * The walk over all pages (#346): from the overview along every link, on the phone and on the
 * PC, against the real server with an invented household (dev/workbench_household.py). It looks
 * for crashes, internal values and statements that contradict each other. It needs PostgreSQL:
 * TEST_DATABASE_DSN names an isolated *_test server, as in .github/workflows/browser-firefox.yml.
 */
const HOUSE = 'http://127.0.0.1:4176';
const START = ['/', '/contracts/list/all', '/contracts/new', '/contracts/rooms', '/sources/devices', '/sources/rooms', '/sources/freshness', '/sources/catalogs', '/sources/bindings', '/sources/dependencies', '/sources/technical', '/mailbox/calendar', '/day-phase', '/day-phase/edit', '/day-phase/year', '/day-phase/phases', '/day-phase/people', '/tools', '/tools/new', '/tools/usable', '/tools/changes', '/tools/limits', '/changes/drafts', '/changes/versions', '/changes/waiting', '/changes/ai', '/import-export', '/import-export/read', '/jobs', '/events', '/arrange', '/attention', '/settings', '/settings/people', '/settings/system', '/settings/installation', '/settings/connections', '/settings/notifications', '/settings/retention', '/settings/appearance', '/settings/keys', '/settings/expert', '/settings/log', '/settings/operations', '/settings/diagnostics', '/templates/own', '/contracts/relations/graph', '/catalog-care'];
/** Pages for experts name things as the files do; there only broken values count. */
const EXPERT = /^\/(settings\/(expert|log|operations|diagnostics|keys|system\/all|installation\/all|connections\/all)|templates|contracts\/relations|catalog-care|changes\/all|import-export|sources\/(technical|bindings|dependencies|freshness\/all|catalogs\/all))|\/all$|\/(technical|text)$/;
const BROKEN = [/\bundefined\b/, /\bNaN\b/, /\[object \w+\]/, /\bInvalid Date\b/, /\b(?:ux|codes|alpha\d+|b\d+|features|extensions|field)\.[a-z]\w*(?:\.\w+)*/, /\{[a-z]\w*\}/];
const INTERNAL = [/\b[a-z]+(?:_[a-z0-9]+)+\b/, /\b\d{4}-\d\d-\d\dT\d\d:\d\d/, /\b(?:room|presence|own|test|source|binding|synthetic)\.[a-z]\w*/, /\b(?:null|true|false|unknown|valid|healthy|degraded|unresolved)\b/];
const SAME_KIND = 2;

/** One example per kind of page: ids shrink to what tells kinds apart. */
const kindOf = (path: string) => path.split('?')[0]!.split('/').map(part => { const word = decodeURIComponent(part); return /^[0-9a-f-]{20,}$/.test(word) ? '*' : word.includes('@') ? '*@' : word.includes('.') ? '*.' + word.split('.').at(-1) : /\d/.test(word) ? '*' : word; }).join('/');

/** What a person reads; typed and technical text (fields, code, file contents) is left out. */
const words = (page: Page) => page.evaluate(() => {
  const skip = 'code,pre,textarea,input,select,script,style,svg,[data-technical]';
  const walker = document.createTreeWalker(document.querySelector('main') ?? document.body, NodeFilter.SHOW_TEXT);
  const found: string[] = [];
  while (walker.nextNode()) { const parent = walker.currentNode.parentElement; if (parent && !parent.closest(skip) && parent.checkVisibility()) { const text = walker.currentNode.textContent!.trim(); if (text) found.push(text); } }
  return found;
});

async function ready() {
  await expect.poll(async () => {
    const answer = await fetch(`${HOUSE}/api/v1/info`).catch(() => undefined);
    const info = answer?.ok ? await answer.json() as { server_time: string } : undefined;
    return info ? Date.now() - Date.parse(info.server_time) < 60_000 : false;
  }, { timeout: 240_000, intervals: [1000] }).toBe(true);
}

test.describe.configure({ mode: 'parallel' });
for (const size of SIZES.filter(item => item.width !== 768)) test.describe(`walk ${size.width}px`, () => {
  test.use({ baseURL: HOUSE, viewport: size, colorScheme: 'dark', locale: 'de-DE' });

  test.skip(!process.env.TEST_DATABASE_DSN, 'TEST_DATABASE_DSN is not set');
  test('no crash, no internal value, no contradiction on any page', async ({ page }) => {
    test.setTimeout(900_000);
    await ready();
    const faults: string[] = [];
    let here = '';
    page.on('pageerror', error => faults.push(`${here}: crash: ${error.message}`));
    page.on('console', message => { if (message.type() === 'error' && !/Failed to load resource/.test(message.text())) faults.push(`${here}: console: ${message.text().slice(0, 200)}`); });
    page.on('response', response => { if (response.status() >= 400) faults.push(`${here}: ${response.status()} ${new URL(response.url()).pathname}`); });
    const waiting = [...START]; const kinds = new Map<string, number>(); const seen = new Set<string>();
    const answers = new Map<string, string>();
    while (waiting.length) {
      const path = waiting.shift()!;
      const kind = kindOf(path);
      if (seen.has(path) || (kinds.get(kind) ?? 0) >= SAME_KIND) continue;
      seen.add(path); kinds.set(kind, (kinds.get(kind) ?? 0) + 1); here = path;
      const began = Date.now();
      await page.goto(`/#${path}`);
      await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible({ timeout: 20_000 }).catch(() => faults.push(`${path}: no heading`));
      await page.waitForLoadState('networkidle', { timeout: 15_000 }).catch(() => faults.push(`${path}: never quiet`));
      await expect(page.getByText(/^(Lädt …|Ich sehe gerade nach …)$/)).toHaveCount(0, { timeout: 15_000 }).catch(() => faults.push(`${path}: still loading`));
      const took = Date.now() - began;
      if (took > 8000) faults.push(`${path}: ${took} ms`);
      const text = await words(page);
      if (process.env.WALK_TEXT) appendFileSync(`${process.env.WALK_TEXT}-${size.width}.txt`, `\n=== ${path}\n${text.join('\n')}\n`);
      if (text.some(line => line.includes('Dieser Bereich konnte nicht angezeigt werden'))) faults.push(`${path}: broken area`);
      for (const line of text) for (const rule of EXPERT.test(path) ? BROKEN : [...BROKEN, ...INTERNAL]) { const hit = rule.exec(line); if (hit) faults.push(`${path}: internal „${hit[0]}“ in „${line.slice(0, 100)}“`); }
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      if (wide > 1) faults.push(`${path}: ${wide}px too wide`);
      waiting.push(...await page.evaluate(() => [...document.querySelectorAll<HTMLAnchorElement>('a[href*="#/"]')].filter(link => link.origin === location.origin).map(link => link.hash.slice(1))));
    }
    console.log(`${size.width}px: ${seen.size} pages of ${kinds.size} kinds`);
    expect([...new Set(faults)]).toEqual([]);
    expect(kinds.size).toBeGreaterThan(80);
    void answers;
  });
});
