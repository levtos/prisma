import { Check, ChevronLeft, ChevronRight, Search, type LucideIcon } from 'lucide-react';
import type { HTMLAttributes, InputHTMLAttributes, ReactNode, Ref } from 'react';
import { Link, type To } from 'react-router';
import { cn } from '@/lib/utils';
import { buttonVariants } from './button';

/**
 * Independent page blocks (UX model, docs/ux/mockups). A block brings its own
 * heading and content and never depends on its neighbours, so it can move to
 * another page or column unchanged.
 */

export function PageHead({ title, sub, action, className }: { title: ReactNode; sub?: ReactNode; action?: ReactNode; className?: string }) {
  return <header data-page-header className={cn('ux-head', className)}>
    <div className="min-w-0"><h1 className="ux-h1">{title}</h1>{sub && <p className="ux-small mt-[5px]">{sub}</p>}</div>
    {action && <div className="ux-actions shrink-0">{action}</div>}
  </header>;
}

export function BackLink({ to, children, onClick }: { to: To; children: ReactNode; onClick?: () => void }) {
  return <Link to={to} onClick={onClick} className="ux-text -mt-[15px] mb-2.5 text-muted max-sm:-mt-[9px]"><ChevronLeft size={18} aria-hidden="true" />{children}</Link>;
}

export function Section({ title, children, aside, className, id }: { title: ReactNode; children: ReactNode; aside?: ReactNode; className?: string; id?: string }) {
  return <section id={id} className={className}>
    <div className="mb-2.5 flex flex-wrap items-center justify-between gap-x-3"><h2 className="ux-h2">{title}</h2>{aside}</div>
    {children}
  </section>;
}

/** One numbered step of a longer form: a plain question and what answers it. */
export function Step({ n, title, children }: { n: number; title: ReactNode; children?: ReactNode }) {
  return <section className="space-y-3">
    <h3 className="ux-h2">{n}. {title}</h3>
    {children}
  </section>;
}

export const Grid = ({ children, className }: { children: ReactNode; className?: string }) => <div className={cn('ux-grid', className)}>{children}</div>;
export const Stack = ({ children, className }: { children: ReactNode; className?: string }) => <div className={cn('ux-stack', className)}>{children}</div>;
export const Actions = ({ children, className }: { children: ReactNode; className?: string }) => <div className={cn('ux-actions', className)}>{children}</div>;

export function Card({ note, pad = true, className, ...props }: HTMLAttributes<HTMLDivElement> & { note?: boolean; pad?: boolean }) {
  return <div className={cn('ux-card', pad && 'ux-pad', note && 'ux-card-note', className)} {...props} />;
}

/** The answer in large type with one short sentence below. */
export function Hero({ children, sub, className, as: Tag = 'p' }: { children: ReactNode; sub?: ReactNode; className?: string; as?: 'p' | 'h2' }) {
  return <div className={className}><Tag className="ux-big">{children}</Tag>{sub && <div className="mt-[5px]">{sub}</div>}</div>;
}

export function IconBox({ icon: Icon }: { icon: LucideIcon }) {
  return <span className="ux-box"><Icon size={18} strokeWidth={1.75} aria-hidden="true" /></span>;
}

export const Rows = ({ children, className, ...props }: HTMLAttributes<HTMLDivElement>) => <div className={cn('ux-card ux-rows', className)} {...props}>{children}</div>;

export interface RowProps {
  title: ReactNode;
  sub?: ReactNode;
  icon?: LucideIcon;
  value?: ReactNode;
  /** Colour of the value; the word itself always carries the meaning. */
  tone?: 'warn' | 'ok' | 'bad';
  to?: To;
  onClick?: () => void;
  /** Question and answer: on a phone the answer stands below the question. */
  answer?: boolean;
  selected?: boolean;
  /** One of several choices on this page: the chosen one says so to everybody. */
  pressed?: boolean;
  aside?: ReactNode;
  className?: string;
  label?: string;
}

/** One line of a list. It is a link, a button or plain text, never a mixture. */
export function Row({ title, sub, icon, value, tone, to, onClick, answer, pressed, selected = pressed, aside, className, label }: RowProps) {
  const body = <>
    {icon && <IconBox icon={icon} />}
    <span className="ux-row-main min-w-0 flex-1">{title}{sub && <span className="ux-small">{sub}</span>}</span>
    {pressed !== undefined ? pressed && <Check size={18} strokeWidth={1.75} className="shrink-0" aria-hidden="true" />
      : value !== undefined && value !== null
      ? <span className={cn('ux-row-value', tone && { warn: '!text-warn', ok: '!text-ok', bad: '!text-bad' }[tone])}>{value}</span>
      : to || onClick ? <ChevronRight size={18} strokeWidth={1.75} className="shrink-0" aria-hidden="true" /> : null}
    {aside}
  </>;
  const classes = cn('ux-row', answer && 'ux-row-answer', selected && 'ux-row-selected', className);
  if (to) return <Link to={to} onClick={onClick} aria-label={label} className={classes}>{body}</Link>;
  if (onClick) return <button type="button" onClick={onClick} aria-label={label} aria-pressed={pressed} className={classes}>{body}</button>;
  return <div className={classes}>{body}</div>;
}

/** A link that leads on, drawn as a button. */
export function ButtonLink({ to, primary, icon: Icon, children, className, onClick }: { to: To; primary?: boolean; icon?: LucideIcon; children: ReactNode; className?: string; onClick?: () => void }) {
  return <Link to={to} onClick={onClick} data-variant={primary ? 'primary' : 'secondary'} className={cn(buttonVariants({ variant: primary ? 'primary' : 'secondary' }), className)}>{Icon && <Icon size={18} strokeWidth={1.75} aria-hidden="true" />}{children}</Link>;
}
export function TextLink({ to, icon: Icon, children, onClick, className }: { to: To; icon?: LucideIcon; children: ReactNode; onClick?: () => void; className?: string }) {
  return <Link to={to} onClick={onClick} className={cn('ux-text', className)}>{Icon && <Icon size={18} strokeWidth={1.75} aria-hidden="true" />}{children}</Link>;
}
export function TextButton({ icon: Icon, children, onClick, className, disabled, ...props }: { icon?: LucideIcon; children: ReactNode; onClick?: () => void; className?: string; disabled?: boolean } & Pick<HTMLAttributes<HTMLButtonElement>, 'aria-expanded' | 'aria-controls'>) {
  return <button type="button" disabled={disabled} onClick={onClick} className={cn('ux-text disabled:opacity-55', className)} {...props}>{Icon && <Icon size={18} strokeWidth={1.75} aria-hidden="true" />}{children}</button>;
}

export function Pill({ pressed, children, onClick }: { pressed: boolean; children: ReactNode; onClick: () => void }) {
  return <button type="button" aria-pressed={pressed} onClick={onClick} className="ux-pill">{children}</button>;
}

export interface Segment { to: To; label: string; current?: boolean }
/** Tabs of one object or area; every tab has its own address. */
export function Segments({ items, label }: { items: Segment[]; label: string }) {
  return <nav aria-label={label} className="ux-seg">{items.map(item => <Link key={item.label} to={item.to} aria-current={item.current ? 'page' : undefined}>{item.label}</Link>)}</nav>;
}

export function SearchField({ label, className, ref, ...props }: { label: string; ref?: Ref<HTMLInputElement> } & Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'placeholder' | 'aria-label'>) {
  return <div className={cn('ux-search', className)}><Search size={18} strokeWidth={1.75} aria-hidden="true" /><input ref={ref} type="search" aria-label={label} placeholder={label} {...props} /></div>;
}
