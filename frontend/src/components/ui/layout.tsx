import { t as uiText } from '@/i18n';
import { AlertTriangle, CircleAlert, Info, Loader2 } from 'lucide-react';
import type { HTMLAttributes, ReactNode } from 'react';
import { cn } from '@/lib/utils';

export function Panel({ className, ...props }: HTMLAttributes<HTMLElement>) {
  return <section className={cn('rounded-[var(--radius-lg)] border border-line bg-panel', className)} {...props} />;
}

export function PanelHeader({ title, aside, description }: { title: ReactNode; aside?: ReactNode; description?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-[22px] py-4 max-sm:px-[15px]">
      <div className="min-w-0">
        <h2 className="ux-h2">{title}</h2>
        {description && <p className="mt-0.5 text-sm text-muted">{description}</p>}
      </div>
      {aside && <div className="flex flex-wrap items-center gap-2">{aside}</div>}
    </header>
  );
}

export function PageHeader({ title, description, actions, pinAction = false }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; pinAction?: boolean }) {
  return (
    <header data-page-header className={cn('ux-head', pinAction && 'max-sm:!grid-cols-[minmax(0,1fr)_auto] max-sm:!items-start')}>
      <div className="min-w-0">
        <h1 className="ux-h1">{title}</h1>
        {description && <p className="ux-small mt-[5px] max-w-3xl">{description}</p>}
      </div>
      {actions && <div className="ux-actions shrink-0">{actions}</div>}
    </header>
  );
}

const noticeTone = {
  info: { icon: Info, cls: 'border-info/40 bg-info/10 text-info' },
  warn: { icon: AlertTriangle, cls: 'text-warn' },
  bad: { icon: CircleAlert, cls: 'border-bad/40 bg-bad/10 text-bad' },
  ok: { icon: Info, cls: 'border-ok/40 bg-ok/10 text-ok' },
};

export function Notice({ tone = 'info', title, children, className, role }: { tone?: keyof typeof noticeTone; title?: ReactNode; children?: ReactNode; className?: string; role?: 'alert' | 'status' }) {
  const { icon: Icon, cls } = noticeTone[tone];
  return (
    <div role={role ?? (tone === 'bad' ? 'alert' : 'status')} className={cn('flex gap-2.5 text-sm', tone !== 'warn' && 'rounded-[var(--radius-md)] border px-3 py-2.5', cls, className)}>
      <Icon size={16} className="mt-0.5 shrink-0" />
      <div className="min-w-0 text-fg">
        {title && <p className="font-medium">{title}</p>}
        {children && <div className={cn('text-muted', title && 'mt-0.5')}>{children}</div>}
      </div>
    </div>
  );
}

export function Spinner({ label = uiText("components.ui.layout.ladt_c8ebc9") }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 py-6 text-sm text-muted">
      <Loader2 size={16} className="animate-spin" />
      {label}
    </div>
  );
}

export function Empty({ title, children, action, icon }: { title: ReactNode; children?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-10 text-center">
      {icon && <div className="text-faint">{icon}</div>}
      <p className="font-medium">{title}</p>
      {children && <p className="max-w-md text-sm text-muted">{children}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function KeyValue({ items }: { items: { label: ReactNode; value: ReactNode }[] }) {
  return (
    <dl className="grid grid-cols-[minmax(7rem,max-content)_1fr] gap-x-4 gap-y-1.5 text-sm">
      {items.map((item, i) => (
        <div key={i} className="contents">
          <dt className="text-muted">{item.label}</dt>
          <dd className="min-w-0 break-words">{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}
