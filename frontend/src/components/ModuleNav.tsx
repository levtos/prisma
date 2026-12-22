import { Layers, Triangle } from 'lucide-react';
import { Link } from 'react-router';
import { t } from '@/i18n';
import { cn } from '@/lib/utils';

/**
 * Only Kaleido modules and the access to the system stand on the left. Opened
 * directly, Prisma is the only module that is really there; a module of another
 * app appears here once Kaleido provides an address for it.
 */
export function ModuleNav({ collapsed = false, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  const label = (text: string) => <span className={collapsed ? 'sr-only' : undefined}>{text}</span>;
  return <nav aria-label={t('ux.shell.moduleNav')}>
    <p className={cn('ux-module-title', collapsed && 'sr-only')}>{t('ux.shell.modules')}</p>
    <Link to="/" onClick={onNavigate} aria-current="true" title={collapsed ? t('product.name') : undefined} className="ux-module"><Triangle size={18} strokeWidth={1.75} aria-hidden="true" />{label(t('product.name'))}</Link>
    <hr className="mt-[18px] border-line" />
    <p className={cn('ux-module-title', collapsed && 'sr-only')}>{t('ux.shell.system')}</p>
    <Link to="/settings/appearance" onClick={onNavigate} title={collapsed ? t('ux.shell.kaleido') : undefined} className="ux-module"><Layers size={18} strokeWidth={1.75} aria-hidden="true" />{label(t('ux.shell.kaleido'))}</Link>
  </nav>;
}
