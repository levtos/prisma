import { t as uiText } from '@/i18n';
import { Menu as MenuIcon, Search, SunMoon } from 'lucide-react';
import { useEffect, useState, type ReactNode } from 'react';
import { expertBack, locate } from '@/lib/navigation';
import { followWorlds, setAppearance, useAppearance, worldId } from '@/lib/appearance';
import type { ColourWorld } from '@/lib/colours';
import { useHouseholdList } from '@/lib/householdList';
import { LayoutPreferencesProvider, useCollapsedNavigation } from './PanelLayout';
import { Link, Outlet, useLocation } from 'react-router';
import { ReadinessBadge } from '@/components/ReadinessBadge';
import { BackLink } from '@/components/ui/blocks';
import { Dialog } from '@/components/ui/dialog';
import { DraftBar } from '@/features/authoring/DraftBar';
import { useLive } from '@/lib/live-context';
import { useActiveRevision, useInfo } from '@/lib/queries';
import { classifySystem } from '@/lib/status';
import { useWideViewport } from '@/lib/viewport';
import { cn } from '@/lib/utils';
import { IssueFocus } from './IssueFocus';
import { AreaNav } from './AreaNav';
import { KaleidoLogo } from './KaleidoLogo';
import { ModuleNav } from './ModuleNav';
import { ConnectionNotice } from './ConnectionNotice';
import { ProjectionNotice } from './ProjectionNotice';
import { WorkStatus } from '@/features/jobs/WorkStatus';
import { RouteScrollRestoration } from './RouteScrollRestoration';
import { FocusRestoration } from './FocusRestoration';
import { SavedCard } from './SavedCard';
import { SaveJobRecovery } from '@/features/jobs/SaveJobRecovery';

const CONNECTION_GRACE_MS = 10_000;

/** Shown only while something needs attention: readiness and connection are separate facts. */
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

const iconButton = 'ux-icon-button';

/** Keeps an own colour world of this device in step with what is stored in Prisma. */
function ColourSync() {
  const { palette } = useAppearance(); const own = worldId(palette) !== null; const { items, ready } = useHouseholdList<ColourWorld>('colour_worlds', own);
  useEffect(() => { if (own && ready) followWorlds(items); }, [own, ready, items]);
  return null;
}

/** The areas stand above the page, Kaleido modules on the left (UX-Lastenheft §3.1). The overview and single pages under „Änderungen“ show the draft themselves; a second bar would repeat them. */
const OWN_DRAFT_PAGE = /^\/changes\/(drafts(\/[^/]+(\/conflict)?)?|versions.*)$/;

export function Shell(_props: { onSetup: () => void }) {
  const info = useInfo();
  const wide = useWideViewport();
  const appearance = useAppearance();
  const [collapsed, setCollapsed] = useCollapsedNavigation(info.data?.installation_id ?? null);
  const { pathname } = useLocation();
  const { module, tool } = locate(pathname);
  const [menu, setMenu] = useState(false);
  useEffect(() => { if (wide) setMenu(false); }, [wide]);
  const label = info.data?.installation_label || uiText('components.Shell.core_contracts_57c8c1');
  const theme = <button type="button" className={iconButton} aria-label={uiText('ux.shell.theme')} title={uiText('ux.shell.theme')} onClick={() => setAppearance({ mode: appearance.resolved === 'dark' ? 'light' : 'dark' })}><SunMoon size={18} strokeWidth={1.75} aria-hidden="true" /></button>;
  const drafts = info.data?.object_storage !== true || pathname.startsWith('/templates') || pathname.startsWith('/definitions') || pathname.startsWith('/changes/drafts');

  return (
    <div className="flex h-full min-h-0">
      {wide && <aside className={cn('shrink-0 overflow-y-auto border-r border-line bg-side px-3', collapsed ? 'w-[74px]' : 'w-56')}>
        <button type="button" aria-expanded={!collapsed} aria-label={uiText('ux.shell.toggleModules')} title={label} onClick={() => setCollapsed(!collapsed)} className="flex h-16 w-full cursor-pointer items-center gap-2.5 px-3 text-lg font-[650] tracking-[-0.03em]">
          <KaleidoLogo />{!collapsed && <span>{uiText('ux.shell.kaleido')}</span>}
        </button>
        <ModuleNav collapsed={collapsed} />
      </aside>}
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="shrink-0 border-b border-line">
          {!wide && <div className="flex h-[50px] items-center px-2 text-[17px]">
            <button type="button" className={iconButton} aria-haspopup="dialog" aria-label={uiText('nav.menu')} title={uiText('nav.menu')} onClick={() => setMenu(true)}><MenuIcon size={18} strokeWidth={1.75} aria-hidden="true" /></button>
            <b className="ml-2.5 flex-1 font-semibold">{uiText('product.name')}</b>
            <StatusChips /><WorkStatus />{theme}
            <Link to="/contracts/list/all?focus=search" className={iconButton} aria-label={uiText('ux.shell.search')} title={uiText('ux.shell.search')}><Search size={18} strokeWidth={1.75} aria-hidden="true" /></Link>
          </div>}
          <div className={cn('flex items-center gap-2', wide ? 'pl-4 pr-4 min-[1051px]:pl-[30px] min-[1051px]:pr-[30px]' : 'px-4')}>
            <AreaNav active={module.id} wide={wide} />
            {wide && <><StatusChips /><WorkStatus />{theme}</>}
          </div>
          {drafts && <div className="px-4 pb-2 empty:hidden"><DraftBar quiet={OWN_DRAFT_PAGE.test(pathname)} /></div>}
        </div>
        <main id="main" className="min-h-0 flex-1 overflow-y-auto">
          <div className="ux-page">
            <div className="grid gap-3 empty:hidden [&:not(:empty)]:mb-5">
              <ConnectionNotice />
              <SaveJobRecovery />
              <SavedCard />
              <ProjectionNotice />
            </div>
            <RouteScrollRestoration />
            <FocusRestoration />
            {tool && !tool.ownBack && pathname !== '/settings/expert' && <BackLink to={expertBack(pathname).to}>{expertBack(pathname).label}</BackLink>}
            <div id="route-content"><LayoutPreferencesProvider value={info.data?.installation_id ?? null}><Outlet /></LayoutPreferencesProvider></div>
            <IssueFocus />
          </div>
        </main>
      </div>
      <ColourSync />
      <Dialog open={menu && !wide} onOpenChange={setMenu} title={uiText('nav.menu')}><ModuleNav onNavigate={() => setMenu(false)} /></Dialog>
    </div>
  );
}
