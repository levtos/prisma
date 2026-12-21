import { Menu } from '@base-ui/react/menu';
import { ChevronDown } from 'lucide-react';
import { useCallback, useLayoutEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { t } from '@/i18n';
import type { NavSection } from '@/lib/navigation';
import { cn } from '@/lib/utils';

const GAP = 4;
const tab = 'inline-flex min-h-11 shrink-0 items-center whitespace-nowrap rounded-[var(--radius)] px-3 text-sm';

/**
 * The sections of a module as horizontal tabs. What does not fit stays reachable
 * under "Mehr" with its full name, and the active section is always visible.
 * A hidden twin row is measured, so the choice never depends on the content.
 */
export function SectionTabs({ sections, activeId }: { sections: NavSection[]; activeId?: string }) {
  const box = useRef<HTMLDivElement>(null);
  const twin = useRef<HTMLDivElement>(null);
  const [shown, setShown] = useState<Set<string>>(() => new Set(sections.map(section => section.id)));

  const measure = useCallback(() => {
    const available = box.current?.clientWidth ?? 0;
    const widths = [...(twin.current?.children ?? [])].map(element => (element as HTMLElement).offsetWidth);
    const moreWidth = widths.pop() ?? 0;
    if (!available || widths.every(width => width === 0)) { setShown(new Set(sections.map(section => section.id))); return; }
    const total = widths.reduce((sum, width) => sum + width, 0) + GAP * (widths.length - 1);
    if (total <= available) { setShown(new Set(sections.map(section => section.id))); return; }
    const budget = available - moreWidth - GAP;
    const ids: string[] = [];
    let used = 0;
    for (const [index, width] of widths.entries()) {
      if (used + width > budget) break;
      ids.push(sections[index]!.id);
      used += width + GAP;
    }
    if (activeId && !ids.includes(activeId)) { if (ids.length) ids.pop(); ids.push(activeId); }
    setShown(new Set(ids));
  }, [sections, activeId]);

  useLayoutEffect(() => {
    measure();
    if (typeof ResizeObserver === 'undefined' || !box.current) return;
    const observer = new ResizeObserver(measure);
    observer.observe(box.current);
    return () => observer.disconnect();
  }, [measure]);

  const hidden = sections.filter(section => !shown.has(section.id));
  const link = (section: NavSection) => <Link key={section.id} to={section.to} aria-current={section.id === activeId ? 'page' : undefined} className={cn(tab, section.id === activeId ? 'bg-accent/10 font-medium text-accent shadow-[inset_0_-2px_0_var(--primary)]' : 'text-muted hover:bg-raised hover:text-fg')}>{section.label}</Link>;
  return <div className="relative border-b border-line px-5 md:px-8">
    <nav ref={box} aria-label={t('nav.sections')} className="flex items-center gap-1 overflow-hidden py-1">
      {sections.filter(section => shown.has(section.id)).map(link)}
      {hidden.length > 0 && <Menu.Root>
        <Menu.Trigger className={cn(tab, 'gap-1 text-muted hover:bg-raised hover:text-fg')} title={t('nav.more.title')}>
          {t('nav.more')}<ChevronDown size={14} aria-hidden="true" />
        </Menu.Trigger>
        <Menu.Portal>
          <Menu.Positioner align="end" sideOffset={4} className="z-30">
            <Menu.Popup className="min-w-56 max-w-[calc(100vw-2rem)] rounded-xl border border-line bg-popover p-1 shadow-pop">
              {hidden.map(section => <Menu.Item key={section.id} render={<Link to={section.to} />} className="flex min-h-11 cursor-pointer items-center rounded-md px-3 py-2 text-sm outline-none data-highlighted:bg-raised">{section.label}</Menu.Item>)}
            </Menu.Popup>
          </Menu.Positioner>
        </Menu.Portal>
      </Menu.Root>}
    </nav>
    <div ref={twin} aria-hidden="true" className="pointer-events-none invisible absolute left-0 top-0 flex h-0 gap-1 overflow-hidden px-5 md:px-8">
      {sections.map(section => <span key={section.id} className={tab}>{section.label}</span>)}
      <span className={cn(tab, 'gap-1')}>{t('nav.more')}<ChevronDown size={14} /></span>
    </div>
  </div>;
}
