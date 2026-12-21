import { t as uiText } from '@/i18n';
import {
  ArrowLeft,
  Mail,
  Cable,
  ChevronsLeft,
  ChevronsRight,
  FileCode2,
  History,
  LayoutDashboard,
  Menu as MenuIcon,
  Settings2,
  Sun,
} from 'lucide-react';
import { useEffect, useState, type ReactNode } from 'react';
import { locate, NAVIGATION, type NavModule } from '@/lib/navigation';
import { LayoutPreferencesProvider, useCollapsedNavigation } from './PanelLayout';
import { Link, Outlet, useLocation } from 'react-router';
import { ReadinessBadge } from '@/components/ReadinessBadge';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { DraftBar } from '@/features/authoring/DraftBar';
import { useLive } from '@/lib/live-context';
import { useActiveRevision, useInfo } from '@/lib/queries';
import { classifySystem } from '@/lib/status';
import { useWideViewport } from '@/lib/viewport';
import { cn } from '@/lib/utils';
import { IssueFocus } from './IssueFocus';
import { HerdIcon } from './Herd';
import { ConnectionNotice } from './ConnectionNotice';
import { ProjectionNotice } from './ProjectionNotice';
import { WorkStatus } from '@/features/jobs/WorkStatus';
import { RouteScrollRestoration } from './RouteScrollRestoration';
import { FocusRestoration } from './FocusRestoration';
import { SectionTabs } from './SectionTabs';
import { SaveJobRecovery } from '@/features/jobs/SaveJobRecovery';

const MODULE_ICONS = { overview: LayoutDashboard, contracts: FileCode2, sources: Cable, mailbox: Mail, 'day-phase': Sun, changes: History, settings: Settings2 };
const CONNECTION_GRACE_MS = 10_000;

/** Top-bar chips: readiness and connection are separate facts. */
export function StatusChips({ extra }: { extra?: ReactNode }) {
  const live = useLive();
  const active = useActiveRevision();
  const info = useInfo();
  const rebuilding = live.connection === 'connecting' || live.connection === 'reconnecting' || live.connection === 'resyncing';
  const [connectionGraceExpired, setConnectionGraceExpired] = useState(false);
  useEffect(() => {
    if (!rebuilding) {
      setConnectionGraceExpired(false);
      return;
    }
    const timeout = setTimeout(() => setConnectionGraceExpired(true), CONNECTION_GRACE_MS);
    return () => clearTimeout(timeout);
  }, [rebuilding]);
  const connecting = rebuilding && !connectionGraceExpired && live.service?.ready === true;
  const conditions = classifySystem({
    service: live.service,
    connection: connecting ? 'connecting' : live.connection,
    hasActiveRegistry: active.data === undefined ? undefined : active.data !== null,
    apiFailure: info.isError ? 'network' : null,
  });
  return <ReadinessBadge conditions={conditions} ready={live.service?.ready === true && live.connection === 'open'} connecting={connecting} revision={active.data?.revision}>{extra}</ReadinessBadge>;
}

const moduleLink = 'flex min-h-11 items-center gap-3 rounded-lg px-3 text-sm';

function ModuleLinks({ active, collapsed = false, onNavigate }: { active: string; collapsed?: boolean; onNavigate?: () => void }) {
  return <>{NAVIGATION.map((module: NavModule) => {
    const Icon = MODULE_ICONS[module.id as keyof typeof MODULE_ICONS];
    const selected = active === module.id;
    return <Link key={module.id} to={module.to} onClick={onNavigate} aria-current={selected ? 'page' : undefined} title={collapsed ? module.label : undefined} className={cn(moduleLink, selected ? 'bg-accent/10 font-medium text-accent shadow-[inset_3px_0_0_var(--primary)]' : 'text-muted hover:bg-raised hover:text-fg', collapsed && 'justify-center px-0')}>
      <Icon size={17} aria-hidden="true" /><span className={collapsed ? 'sr-only' : 'min-w-0 [overflow-wrap:anywhere]'}>{module.label}</span>
    </Link>;
  })}</>;
}

export function Shell(_props: { onSetup: () => void }) {
  const info = useInfo();
  const wide = useWideViewport();
  const [collapsed, setCollapsed] = useCollapsedNavigation(info.data?.installation_id ?? null);
  const { pathname } = useLocation();
  const { module, section, tool } = locate(pathname);
  const [menu, setMenu] = useState(false);
  useEffect(() => { if (wide) setMenu(false); }, [wide]);
  const label = info.data?.installation_label || uiText('components.Shell.core_contracts_57c8c1');
  const rail = wide && (
    <aside className={cn('flex shrink-0 flex-col border-r border-line bg-panel transition-[width] duration-150', collapsed ? 'w-14' : 'w-64')}>
      <div className="flex h-14 items-center gap-2.5 border-b border-line px-3.5">
        <HerdIcon />
        {!collapsed && <div className="min-w-0 leading-tight">
          <p className="truncate text-sm font-semibold">{uiText('product.name')}</p>
          <p className="truncate text-[11px] text-faint">{label}</p>
        </div>}
      </div>
      <nav aria-label={uiText('nav.modules')} className="flex-1 space-y-0.5 overflow-y-auto p-2"><ModuleLinks active={module.id} collapsed={collapsed} /></nav>
      <div className="flex items-center justify-between gap-1 border-t border-line p-2">
        <Button variant="ghost" size="icon" aria-expanded={!collapsed} aria-label={collapsed ? uiText("components.Shell.navigation_ausklappen_9adc95") : uiText("components.Shell.navigation_einklappen_6b094c")} onClick={() => setCollapsed(!collapsed)}>
          {collapsed ? <ChevronsRight size={16} /> : <ChevronsLeft size={16} />}
        </Button>
      </div>
    </aside>
  );

  return (
    <div className="flex h-full min-h-0">
      {rail}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex min-h-14 shrink-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line bg-panel/70 px-5 py-2 backdrop-blur">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
            {!wide && <Button variant="secondary" aria-haspopup="dialog" onClick={() => setMenu(true)}><MenuIcon size={16} aria-hidden="true" />{uiText('nav.menu')}</Button>}
            <StatusChips /><WorkStatus />
          </div>
          {(info.data?.object_storage !== true || pathname.startsWith('/templates') || pathname.startsWith('/definitions') || pathname.startsWith('/changes/drafts')) && <DraftBar />}
        </header>
        {module.sections.length > 1 && <SectionTabs sections={module.sections} activeId={section?.id} />}
        <main id="main" className="min-h-0 flex-1 overflow-y-auto px-5 py-5 md:px-8">
          <ConnectionNotice />
          <SaveJobRecovery />
          <ProjectionNotice />
          <RouteScrollRestoration />
          <FocusRestoration />
          {tool && pathname !== '/settings/expert' && <Link to="/settings/expert" className="mb-3 inline-flex min-h-11 items-center gap-1.5 text-sm text-muted hover:text-fg"><ArrowLeft size={14} aria-hidden="true" />{uiText('nav.backToExpert')}</Link>}
          <div id="route-content"><LayoutPreferencesProvider value={info.data?.installation_id ?? null}><Outlet /></LayoutPreferencesProvider></div>
          <IssueFocus />
        </main>
      </div>
      <Dialog open={menu && !wide} onOpenChange={setMenu} title={uiText('nav.menu.title')} description={label}>
        <nav aria-label={uiText('nav.modules')} className="space-y-0.5"><ModuleLinks active={module.id} onNavigate={() => setMenu(false)} /></nav>
      </Dialog>
    </div>
  );
}
