import { expect, test, type Browser, type BrowserContext, type Page } from '@playwright/test';

/**
 * Opening the start page never waits (#323), against the real HTTP and WebSocket
 * API with its in-memory store (dev/workbench_demo.py). Devices behind Ingress
 * share one address; their sessions are what keeps their allowances apart.
 */
const LIVE = 'http://127.0.0.1:4175';
test.use({ baseURL: LIVE, locale: 'de-DE' });
test.describe.configure({ mode: 'serial' });

async function device(browser: Browser, session: string) {
  const context = await browser.newContext({ baseURL: LIVE, locale: 'de-DE' });
  await context.addCookies([{ name: 'ingress_session', value: session, url: LIVE }]);
  return context;
}

function watch(context: BrowserContext) {
  const limited: string[] = [];
  context.on('response', response => { if (response.status() === 429) limited.push(new URL(response.url()).pathname); });
  return limited;
}

/** The page counts as open once its own content stands there without a waiting message. */
async function open(page: Page) {
  await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible({ timeout: 8000 });
  await expect(page.getByText('Lädt …')).toHaveCount(0, { timeout: 8000 });
  await expect(page.getByText(/Gerade ist viel los/)).toHaveCount(0);
}

test('ten fast reloads open the start page every time', async ({ browser }) => {
  const context = await device(browser, 'device-reload');
  const limited = watch(context);
  const page = await context.newPage();
  await page.goto('/#/overview');
  await open(page);
  for (let turn = 0; turn < 10; turn++) {
    await page.reload();
    await open(page);
  }
  expect(limited).toEqual([]);
  await context.close();
});

test('three windows open at the same time', async ({ browser }) => {
  const context = await device(browser, 'device-windows');
  const limited = watch(context);
  const pages = await Promise.all([context.newPage(), context.newPage(), context.newPage()]);
  await Promise.all(pages.map(async page => { await page.goto('/#/overview'); await open(page); }));
  await Promise.all(pages.map(async page => { await page.reload(); await open(page); }));
  expect(limited).toEqual([]);
  await context.close();
});

test('two devices behind Ingress do not slow each other down', async ({ browser }) => {
  const contexts = await Promise.all([device(browser, 'device-one'), device(browser, 'device-two')]);
  const limited = contexts.map(watch);
  const pages = await Promise.all(contexts.map(context => context.newPage()));
  await Promise.all(pages.map(async page => { await page.goto('/#/overview'); await open(page); }));
  for (let turn = 0; turn < 10; turn++) await Promise.all(pages.map(async page => { await page.reload(); await open(page); }));
  expect(limited.flat()).toEqual([]);
  await Promise.all(contexts.map(context => context.close()));
});
