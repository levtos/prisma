import { t } from '@/i18n';

/**
 * Navigation of Prisma 2.0 (UX-Lastenheft §3.1, tools since #346): the areas are tabs above
 * the page, the rail on the left holds Kaleido modules only.
 * Existing page addresses stay valid; only their grouping changed.
 */
export interface NavSection {
  id: string;
  to: string;
  label: string;
  /** More paths that keep this section active (detail pages, legacy variants). */
  also?: string[];
}
export interface NavModule {
  id: string;
  label: string;
  to: string;
  /** Which pages belong to the area. The pages lead to each other themselves; there is no second row of tabs. */
  sections: NavSection[];
}
/** `ownBack`: the pages name their own way back, so the shell adds none. */
export interface ExpertTool { id: string; to: string; label: string; description: string; also?: string[]; ownBack?: boolean }

export const EXPERT_TOOLS: ExpertTool[] = [
  { id: 'templates', to: '/templates/own', label: t('alpha7.nav.templates'), description: t('expert.templates.description'), also: ['/templates'] },
  { id: 'relations', to: '/contracts/relations/graph', label: t('alpha7.nav.relations'), description: t('expert.relations.description'), also: ['/contracts/relations'] },
  { id: 'diagnostics', to: '/settings/diagnostics', label: t('alpha7.nav.diagnostics'), description: t('expert.diagnostics.description'), also: ['/settings/diagnostics'] },
  { id: 'log', to: '/settings/log', label: t('alpha7.nav.log'), description: t('expert.log.description') },
  { id: 'transfer', to: '/catalog-care/title-sync', label: t('expert.transfer.label'), description: t('expert.transfer.description'), also: ['/catalog-care/classes'] },
  { id: 'catalog-care', to: '/catalog-care', label: t('alpha10.catalog.navigation'), description: t('expert.catalogCare.description') },
  { id: 'operations', to: '/settings/operations', label: t('b26.operations.title'), description: t('expert.operations.description') },
  { id: 'access', to: '/settings/keys', label: t('expert.access.label'), description: t('expert.access.description'), ownBack: true },
];

const expertPaths = EXPERT_TOOLS.flatMap(tool => [tool.to, ...(tool.also ?? [])]);

/** The way back from an expert page: one level up, named after that page. */
export function expertBack(pathname: string): { to: string; label: string } {
  if (pathname === '/templates/all' || pathname === '/templates/built-in' || pathname.startsWith('/templates/details/')) return { to: '/templates/own', label: t('alpha7.nav.templates') };
  if (pathname.startsWith('/settings/diagnostics/')) return { to: '/settings/diagnostics', label: t('alpha7.nav.diagnostics') };
  // A full view sits next to its plain page; the picture of the relations is named after the graph address.
  const full = EXPERT_TOOLS.find(tool => pathname === `${tool.to.replace('/graph', '')}/all`);
  if (pathname === '/catalog-care/catalogs') return { to: '/catalog-care', label: t('alpha10.catalog.navigation') };
  if (pathname.startsWith('/catalog-care/titles')) return { to: '/catalog-care', label: t('alpha10.catalog.navigation') };
  return full ? { to: full.to, label: full.label } : { to: '/settings/expert', label: t('expert.title') };
}

export const NAVIGATION: NavModule[] = [
  { id: 'overview', label: t('alpha7.nav.overview'), to: '/', sections: [] },
  { id: 'contracts', label: t('alpha7.nav.contracts'), to: '/contracts/list/all', sections: [
    { id: 'list', to: '/contracts/list/all', label: t('alpha7.nav.mine'), also: ['/contracts/view', '/contracts/new', '/contracts/select', '/contracts/rooms'] },
  ] },
  { id: 'sources', label: t('alpha7.nav.sources'), to: '/sources/devices', sections: [
    { id: 'devices', to: '/sources/devices', label: t('alpha7.nav.devices'), also: ['/sources/technical', '/sources/link', '/sources/needs', '/sources/edit', '/sources/move', '/sources/manual', '/sources/device', '/sources/assumed', '/sources/rooms'] },
    { id: 'freshness', to: '/sources/freshness', label: t('b4.title') },
    { id: 'bindings', to: '/sources/bindings', label: t('alpha7.nav.bindings') },
    { id: 'dependencies', to: '/sources/dependencies', label: t('alpha7.nav.dependencies') },
  ] },
  { id: 'mediathek', label: t('mediathek.title'), to: '/mediathek', sections: [
    { id: 'library', to: '/mediathek', label: t('mediathek.title') },
  ] },
  { id: 'mailbox', label: t('somnus.mailbox'), to: '/mailbox/calendar', sections: [
    { id: 'calendar', to: '/mailbox/calendar', label: t('somnus.calendar') },
  ] },
  { id: 'day-phase', label: t('nav.dayPhase'), to: '/day-phase', sections: [
    { id: 'today', to: '/day-phase', label: t('nav.today') },
    { id: 'edit', to: '/day-phase/edit', label: t('nav.editTimes') },
    { id: 'year', to: '/day-phase/year', label: t('nav.yearPreview') },
  ] },
  { id: 'tools', label: t('ux.tools.title'), to: '/tools', sections: [
    { id: 'files', to: '/tools', label: t('ux.tools.title') },
    { id: 'usable', to: '/tools/usable', label: t('ux.tools.usable.title') },
    { id: 'own-changes', to: '/tools/changes', label: t('ux.ai.own.title') },
    { id: 'limits', to: '/tools/limits', label: t('ux.tools.limits.title') },
  ] },
  { id: 'changes', label: t('nav.changes'), to: '/changes/drafts', sections: [
    { id: 'drafts', to: '/changes/drafts', label: t('alpha7.nav.drafts'), also: ['/changes/drafts', '/changes/all/drafts', '/changes/waiting', '/changes/ai'] },
    { id: 'versions', to: '/changes/versions', label: t('nav.versionsWhole'), also: ['/changes/all/versions'] },
    { id: 'files', to: '/import-export', label: t('nav.files') },
    { id: 'jobs', to: '/jobs', label: t('nav.jobs') },
  ] },
  { id: 'settings', label: t('alpha7.nav.settings'), to: '/settings', sections: [
    { id: 'home', to: '/settings', label: t('alpha7.nav.settings'), also: ['/settings/people'] },
    { id: 'system', to: '/settings/system', label: t('nav.health') },
    { id: 'installation', to: '/settings/installation', label: t('nav.setupAndConnections'), also: ['/settings/connections'] },
    { id: 'notifications', to: '/settings/notifications', label: t('alpha9.notifications.title') },
    { id: 'retention', to: '/settings/retention', label: t('alpha9.retention.title') },
    { id: 'appearance', to: '/settings/appearance', label: t('nav.appearance') },
    { id: 'expert', to: '/settings/expert', label: t('nav.expert'), also: expertPaths },
  ] },
];

const within = (pathname: string, base: string) => pathname === base || pathname.startsWith(base.endsWith('/') ? base : base + '/');
/** Length of the longest base path of the section that contains the path, or -1: the most specific section wins. */
const specificity = (section: NavSection, pathname: string) => Math.max(-1, ...[section.to, ...(section.also ?? [])].filter(path => within(pathname, path)).map(path => path.length));

/** The module and section a path belongs to. Unknown paths belong to the overview. */
export function locate(pathname: string): { module: NavModule; section?: NavSection; tool?: ExpertTool } {
  const overview = NAVIGATION[0]!;
  if (pathname === '/') return { module: overview };
  // The expert tools win over a module that shares a path prefix (templates, relations, catalog care).
  const tool = EXPERT_TOOLS.find(entry => within(pathname, entry.to) || (entry.also ?? []).some(path => within(pathname, path)));
  if (tool) { const module = NAVIGATION.find(entry => entry.id === 'settings')!; return { module, section: module.sections.find(section => section.id === 'expert'), tool }; }
  for (const module of NAVIGATION) {
    const section = module.sections.reduce<NavSection | undefined>((best, entry) => specificity(entry, pathname) > (best ? specificity(best, pathname) : -1) ? entry : best, undefined);
    if (section) return { module, section };
  }
  return { module: overview };
}

/** Keep saved links and validation pointers usable after the module split. */
export function legacyTarget(path: string, search = ''): string {
  const query = new URLSearchParams(search);
  if (within(path, '/sources/catalogs') || path === '/sources' && query.get('tab') === 'catalogs') {
    if (path === '/sources/catalogs/all' || ['/sources', '/sources/catalogs'].includes(path) &&
        ['tab', 'catalog_id', 'item', 'new', 'add'].some(key => query.has(key))) return '/catalog-care/catalogs' + search;
    if (['/sources/catalogs/lists', '/sources/catalogs/classes', '/sources/catalogs/history'].includes(path)) {
      return path.replace('/sources/catalogs', '/catalog-care/titles') + search;
    }
    if (path === '/sources/catalogs/master') {
      query.set('group', 'true');
      return '/mediathek/titel?' + query;
    }
    if (path === '/sources/catalogs/entry') return '/mediathek/titel' + search;
    return '/mediathek' + search;
  }
  let target = path;
  if (path === '/contracts/import/json') return '/import-export/read' + search;
  if (path === '/changes/transfer') return '/import-export' + search;
  if (['/contracts/list/all', '/contracts/new', '/contracts/relations/graph'].includes(path)) return path + search;
  if (path === '/contracts' || path === '/contracts/select/contract') target = '/contracts/list/all';
  else if (/^\/contracts\/[^/]+$/.test(path)) target = path.replace('/contracts/', '/contracts/view/');
  else if (path === '/definitions') target = '/templates/own';
  else if (path.startsWith('/definitions/')) target = path.replace('/definitions/', '/templates/details/');
  else if (path === '/sources') target = `/sources/${['bindings', 'dependencies'].includes(query.get('tab') ?? '') ? query.get('tab') : 'devices'}`;
  else if (path === '/registry') target = query.get('tab') === 'revisions' ? '/changes/versions' : '/changes/drafts';
  else if (path.startsWith('/registry/drafts/')) target = path.replace('/registry/drafts/', '/changes/drafts/');
  else if (path === '/graph') target = '/contracts/relations/graph';
  else if (path === '/diagnostics') target = '/settings/diagnostics';
  // The tools have an area of their own since 2.0.0b2.
  else if (path === '/settings/extensions' || path.startsWith('/settings/extensions/')) target = path.replace('/settings/extensions', '/tools');
  else if (path === '/admin') target = '/settings/system';
  return target + search;
}
