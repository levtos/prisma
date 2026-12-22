import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import { LoaderCircle, TriangleAlert, X } from 'lucide-react';
import { t } from '@/i18n';
import { Button } from '@/components/ui/button';
import type { Condition, ConditionKind } from '@/lib/status';

const ACTIONS: Record<ConditionKind, { to: string; message: string; label: string }> = {
  empty_configuration: { to: '/changes/drafts', message: t('alpha7.status.empty'), label: t('alpha9.readiness.configurationLink') },
  retention_missing: { to: '/settings/retention', message: t('alpha9.readiness.retentionMissing'), label: t('alpha9.readiness.retentionLink') },
  condition_unchecked: { to: '/settings/system', message: t('alpha9.readiness.notCheckable'), label: t('alpha9.readiness.open') },
  overload: { to: '/settings/diagnostics', message: t('alpha9.readiness.overload'), label: t('alpha7.status.diagnose') },
  setup_incomplete: { to: '/settings/installation', message: t('alpha7.status.setup'), label: t('alpha7.status.configure') },
  readiness_pending: { to: '/settings/connections', message: t('alpha7.status.snapshot'), label: t('alpha7.status.configure') },
  limited_source: { to: '/settings/connections', message: t('alpha7.status.ha'), label: t('alpha7.status.connection') },
  publication_unconfirmed: { to: '/settings/system', message: t('alpha7.status.publication'), label: t('alpha7.status.system') },
  connection_lost: { to: '/settings/connections', message: t('alpha7.status.disconnected'), label: t('alpha7.status.connection') },
  persistence_failure: { to: '/settings/connections', message: t('alpha7.status.database'), label: t('alpha7.status.connection') },
  system_fault: { to: '/settings/diagnostics', message: t('alpha7.status.fault'), label: t('alpha7.status.diagnose') },
};

export function ConditionRow({ condition }: { condition: Condition }) {
  const unknownTargets: Record<string, ConditionKind> = { supervisor_options: 'setup_incomplete', database: 'persistence_failure', active_configuration: 'empty_configuration', history_retention: 'retention_missing', first_ha_state: 'readiness_pending', ha_connection: 'limited_source', publication: 'publication_unconfirmed', input_capacity: 'overload' };
  const action = ACTIONS[condition.kind === 'condition_unchecked' && condition.code ? unknownTargets[condition.code] ?? condition.kind : condition.kind];
  return <li className="flex items-start justify-between gap-4 border-b border-line py-3 last:border-0">
    <span className="min-w-0 text-sm"><strong className="block font-medium">{condition.title}</strong><span className="mt-1 block text-muted">{condition.detail}</span></span>
    <Link to={action.to} className="shrink-0 text-sm font-medium text-fg underline underline-offset-4">{action.label}</Link>
  </li>;
}

/**
 * One accessible status entry point beside the light switch. It appears only while
 * a condition is open: a healthy Prisma stays silent (details: Wie geht es Prisma?).
 */
export function ReadinessBadge({ conditions, ready, connecting = false, revision, children }: { conditions: Condition[]; ready: boolean; connecting?: boolean; revision?: number; children?: ReactNode }) {
  const [pinned, setPinned] = useState(false);
  const wrapper = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const id = useId();
  const open = pinned;
  const waiting = !ready && conditions.length === 0;
  const complete = ready && conditions.length === 0;
  const label = complete
    ? t('alpha7.status.ready')
    : waiting && connecting
      ? t('alpha7.status.connecting')
      : t('alpha7.status.notReady', { count: Math.max(1, conditions.length) });
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => { if (!wrapper.current?.contains(event.target as Node)) setPinned(false) };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open]);
  const close = () => { setPinned(false); trigger.current?.focus(); };
  if (complete) return children ? <>{children}</> : null;
  return <div className="flex items-center gap-2">
    <div ref={wrapper} className="relative" onKeyDown={event => { if (event.key === 'Escape') { event.preventDefault(); close(); } }}>
      <button ref={trigger} type="button" aria-haspopup="dialog" aria-expanded={open} aria-controls={id} aria-label={label} title={label} className="ux-icon-button" onClick={() => setPinned(!pinned)}>
        {waiting ? <LoaderCircle size={18} strokeWidth={1.75} className="animate-spin text-muted" aria-hidden="true" /> : <TriangleAlert size={18} strokeWidth={1.75} className={conditions.some(condition => condition.tone === 'bad') ? 'text-bad' : 'text-warn'} aria-hidden="true" />}
      </button>
      {open && <div id={id} role="dialog" aria-label={t('alpha7.status.conditions')} className="fixed right-3 top-14 z-40 w-[min(34rem,calc(100vw-24px))] pt-2">
        <div className="max-h-[70vh] overflow-y-auto rounded-xl border border-line-strong bg-panel p-4 shadow-2xl">
          <div className="flex items-center justify-between gap-3"><p className="font-semibold">{t('alpha7.status.conditions')}</p><Button variant="ghost" size="icon" aria-label={t('alpha7.status.close')} onClick={close}><X size={15} /></Button></div>
          {conditions.length ? <ul>{conditions.map(condition => <ConditionRow key={condition.code ?? condition.kind} condition={condition} />)}</ul> : waiting ? <p className="py-3 text-sm text-muted">{t('alpha7.status.waiting')} <Link to="/settings/connections" className="text-fg underline">{t('alpha7.status.connection')}</Link></p> : null}
          <p className="mt-3 text-sm text-muted">{revision ? t('alpha7.status.version', { count: revision }) : t('alpha9.header.noConfiguration')}</p>
        </div>
      </div>}
    </div>
    {children}
  </div>;
}
