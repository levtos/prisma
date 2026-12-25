import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { Workbench } from '@/Workbench';
import { fitting } from '@/lib/fitting';
import { legacyTarget, locate } from '@/lib/navigation';
import { installFakeApi } from '../../test/fakeApi';
import { idleLive } from '../../test/harness';

function app(hash: string) {
  window.location.hash = hash;
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Workbench onSetup={() => {}} live={idleLive()} /></QueryClientProvider>);
}
const width = (value: number) => { Object.defineProperty(window, 'innerWidth', { configurable: true, writable: true, value }); window.dispatchEvent(new Event('resize')); };
beforeEach(() => { sessionStorage.clear(); localStorage.clear(); installFakeApi(); });
afterEach(() => width(1024));

describe('locate', () => {
  it.each([
    ['/', 'overview', undefined],
    ['/contracts/view/room', 'contracts', 'list'],
    ['/sources/freshness', 'sources', 'freshness'],
    ['/sources/rooms', 'sources', 'devices'],
    ['/contracts/rooms', 'contracts', 'list'],
    ['/day-phase/year', 'day-phase', 'year'],
    ['/changes/versions', 'changes', 'versions'],
    ['/settings/appearance', 'settings', 'appearance'],
    ['/tools', 'tools', 'files'],
    ['/tools/template/example', 'tools', 'files'],
    ['/settings', 'settings', 'home'],
    ['/settings/people', 'settings', 'home'],
    ['/unknown/path', 'overview', undefined],
  ])('puts %s into module %s, section %s', (path, module, section) => {
    const place = locate(path);
    expect(place.module.id).toBe(module);
    expect(place.section?.id).toBe(section);
  });
  it('keeps the expert tools inside Einstellungen, even where a module shares their path prefix', () => {
    for (const path of ['/templates/own', '/catalog-care/classes', '/contracts/relations/graph', '/settings/keys']) {
      const place = locate(path);
      expect([place.module.id, place.section?.id, Boolean(place.tool)], path).toEqual(['settings', 'expert', true]);
    }
  });
});

describe('the tools have an area of their own (#346)', () => {
  it('keeps every old address usable', async () => {
    expect(legacyTarget('/settings/extensions')).toBe('/tools');
    expect(legacyTarget('/settings/extensions/template/example', '?tab=a')).toBe('/tools/template/example?tab=a');
    app('#/settings/extensions');
    await waitFor(() => expect(window.location.hash).toBe('#/tools'));
    expect(await screen.findByRole('link', { name: 'Werkzeuge' })).toHaveAttribute('aria-current', 'page');
  });
});

describe('below 901 px', () => {
  it('opens the menu in a dialog, closes it with Escape and returns the focus to the button', async () => {
    width(600);
    const user = userEvent.setup();
    app('#/contracts/list/all');
    const opener = await screen.findByRole('button', { name: 'Menü' });
    expect(screen.queryByRole('navigation', { name: 'Module und System' })).not.toBeInTheDocument();
    await user.click(opener);
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getAllByRole('link').map(link => link.textContent)).toEqual(['Prisma', 'Kaleido']);
    expect(within(dialog).getByRole('link', { name: 'Prisma' })).toHaveAttribute('aria-current', 'true');
    await user.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(opener).toHaveFocus();
  });
  it('closes the menu after choosing the system access', async () => {
    width(600);
    const user = userEvent.setup();
    app('#/contracts/list/all');
    await user.click(await screen.findByRole('button', { name: 'Menü' }));
    await user.click(within(await screen.findByRole('dialog')).getByRole('link', { name: 'Kaleido' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(window.location.hash).toBe('#/settings/appearance');
  });
});

describe('the eight areas', () => {
  const narrow = { widths: { overview: 80, contracts: 60, 'day-phase': 80, sources: 50, mailbox: 60, tools: 90, changes: 90, settings: 100, more: 60 }, gap: 12 };
  const order = (active: string) => [active, ...['overview', 'contracts', 'day-phase', 'sources', 'mailbox', 'tools', 'changes', 'settings'].filter(id => id !== active)];
  it('keeps the active area visible in every width and shows all of them when they fit', () => {
    expect([...fitting(narrow.widths, order('overview'), 340, 60, 12)]).toEqual(['overview', 'contracts', 'day-phase']);
    expect(fitting(narrow.widths, order('settings'), 340, 60, 12).has('settings')).toBe(true);
    expect([...fitting(narrow.widths, order('changes'), 40, 60, 12)]).toEqual(['changes']);
    expect(fitting(narrow.widths, order('overview'), 900, 60, 12).size).toBe(8);
  });
});

describe('section tabs', () => {
  const originals = { client: Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'clientWidth'), offset: Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'offsetWidth') };
  afterEach(() => {
    if (originals.client) Object.defineProperty(HTMLElement.prototype, 'clientWidth', originals.client); else delete (HTMLElement.prototype as unknown as Record<string, unknown>).clientWidth;
    if (originals.offset) Object.defineProperty(HTMLElement.prototype, 'offsetWidth', originals.offset); else delete (HTMLElement.prototype as unknown as Record<string, unknown>).offsetWidth;
  });
  it('moves what does not fit under "Mehr", keeps the active section visible and names every entry in full', async () => {
    Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, value: 300 });
    Object.defineProperty(HTMLElement.prototype, 'offsetWidth', { configurable: true, value: 100 });
    const user = userEvent.setup();
    // #323: the settings lead to each other from their start page; the tab row lives on for the technical source pages.
    app('#/sources/bindings');
    const tabs = await screen.findByRole('navigation', { name: 'Bereiche' });
    expect(within(tabs).getByRole('link', { name: 'Verknüpfungen' })).toHaveAttribute('aria-current', 'page');
    const more = within(tabs).getByRole('button', { name: /Mehr/ });
    await user.click(more);
    const menu = await screen.findByRole('menu');
    expect(within(menu).getByRole('menuitem', { name: 'Abhängigkeiten' })).toBeVisible();
    expect(within(menu).queryByRole('menuitem', { name: 'Verknüpfungen' })).not.toBeInTheDocument();
  });
  it('shows every section when there is room', async () => {
    app('#/sources/bindings');
    const tabs = await screen.findByRole('navigation', { name: 'Bereiche' });
    expect(within(tabs).queryByRole('button', { name: /Mehr/ })).not.toBeInTheDocument();
    expect(within(tabs).getAllByRole('link')).toHaveLength(3);
  });
  it('leads to every settings page from the start page, without a tab row', async () => {
    app('#/settings');
    await screen.findByRole('heading', { level: 1, name: 'Was möchtest du einstellen?' });
    const targets = within(screen.getByRole('main')).getAllByRole('link').map(link => link.getAttribute('href'));
    for (const page of ['system', 'installation', 'connections', 'people', 'appearance', 'notifications', 'retention', 'keys', 'expert']) expect(targets, page).toContain(`#/settings/${page}`);
    expect(screen.queryByRole('navigation', { name: 'Bereiche' })).not.toBeInTheDocument();
  });
});

describe('Zurück', () => {
  it('focuses the link that opened the page again', async () => {
    const user = userEvent.setup();
    app('#/settings/expert');
    const opener = await screen.findByRole('link', { name: /^Protokoll/ }); // #323: rows carry their question in the name
    await user.click(opener);
    await screen.findByRole('link', { name: 'Expertenbereich' }); // #323: back link named after its target
    act(() => window.history.back());
    await waitFor(() => expect(screen.getByRole('link', { name: /^Protokoll/ })).toHaveFocus());
  });
});
