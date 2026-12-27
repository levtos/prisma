import { ChevronDown } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { t } from '@/i18n';
import { useFittingEntries } from '@/lib/fitting';
import { NAVIGATION } from '@/lib/navigation';
import { cn } from '@/lib/utils';
import { Dialog } from './ui/dialog';
import { Row, Rows } from './ui/blocks';

/** What a phone keeps next to "Mehr", after the active area. */
const IMPORTANT = ['overview', 'contracts', 'day-phase', 'sources', 'mediathek', 'mailbox', 'tools', 'changes', 'settings'];

/** The areas of Prisma as tabs. "Mehr" spells all of them out; the active one is always visible. */
export function AreaNav({ active, wide }: { active: string; wide: boolean }) {
  const [open, setOpen] = useState(false);
  const { box, twin, shown } = useFittingEntries([active, ...IMPORTANT.filter(id => id !== active)], wide ? 20 : 14);
  const more = <>{t('nav.more')}<ChevronDown size={18} strokeWidth={1.75} aria-hidden="true" /></>;
  return <div className="relative min-w-0 flex-1">
    <nav aria-label={t('ux.shell.areas')} className="min-w-0"><div ref={box} className={cn('flex min-w-0 items-center', wide ? 'gap-[14px] min-[1051px]:gap-[22px]' : 'justify-between gap-3')}>
      {NAVIGATION.filter(area => shown.has(area.id)).map(area => <Link key={area.id} to={area.to} aria-current={area.id === active ? 'page' : undefined} className="ux-area">{area.label}</Link>)}
      {shown.size < NAVIGATION.length && <button type="button" aria-haspopup="dialog" onClick={() => setOpen(true)} className="ux-area">{more}</button>}
    </div></nav>
    <div ref={twin} aria-hidden="true" className="pointer-events-none invisible absolute left-0 top-0 flex h-0 w-max gap-3 overflow-hidden">
      {/* The active tab is bold and therefore a little wider: always measure the bold width. */}
      {NAVIGATION.map(area => <span key={area.id} data-entry={area.id} className="ux-area !font-semibold">{area.label}</span>)}
      <span data-entry="more" className="ux-area">{more}</span>
    </div>
    <Dialog open={open} onOpenChange={setOpen} title={t('nav.more')}>
      <nav aria-label={t('ux.shell.allAreas')}><Rows>{NAVIGATION.map(area => <Row key={area.id} title={area.label} to={area.to} onClick={() => setOpen(false)} selected={area.id === active} />)}</Rows></nav>
    </Dialog>
  </div>;
}
