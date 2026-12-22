import { Menu } from '@base-ui/react/menu';
import { ChevronDown } from 'lucide-react';
import { Link } from 'react-router';
import { t } from '@/i18n';
import { useFittingEntries } from '@/lib/fitting';
import type { NavSection } from '@/lib/navigation';

const more = <span className="inline-flex items-center gap-1">{t('nav.more')}<ChevronDown size={14} aria-hidden="true" /></span>;

/**
 * The sections of an area as tabs. What does not fit stays reachable under
 * "Mehr" with its full name, and the active section is always visible.
 */
export function SectionTabs({ sections, activeId }: { sections: NavSection[]; activeId?: string }) {
  const ids = sections.map(section => section.id);
  const { box, twin, shown } = useFittingEntries(activeId ? [activeId, ...ids.filter(id => id !== activeId)] : ids, 3);
  const hidden = sections.filter(section => !shown.has(section.id));
  return <div className="relative">
    <div ref={box}>
      <nav aria-label={t('nav.sections')} className="ux-seg !flex-nowrap">
        {sections.filter(section => shown.has(section.id)).map(section => <Link key={section.id} to={section.to} aria-current={section.id === activeId ? 'page' : undefined}>{section.label}</Link>)}
        {hidden.length > 0 && <Menu.Root>
          <Menu.Trigger title={t('nav.more.title')}>{more}</Menu.Trigger>
          <Menu.Portal>
            <Menu.Positioner align="end" sideOffset={4} className="z-30">
              <Menu.Popup className="min-w-56 max-w-[calc(100vw-2rem)] rounded-xl border border-line bg-popover p-1 shadow-pop">
                {hidden.map(section => <Menu.Item key={section.id} render={<Link to={section.to} />} className="flex min-h-11 cursor-pointer items-center rounded-md px-3 py-2 text-sm outline-none data-highlighted:bg-soft">{section.label}</Menu.Item>)}
              </Menu.Popup>
            </Menu.Positioner>
          </Menu.Portal>
        </Menu.Root>}
      </nav>
    </div>
    {/* The frame clips the measuring copy, which is wider than the page and would make it scroll sideways. */}
    <div aria-hidden="true" className="pointer-events-none invisible absolute inset-x-0 top-0 h-0 overflow-hidden"><div ref={twin} className="ux-seg !w-max !max-w-none !flex-nowrap">
      {sections.map(section => <span key={section.id} data-entry={section.id}>{section.label}</span>)}
      <span data-entry="more">{more}</span>
    </div></div>
  </div>;
}
