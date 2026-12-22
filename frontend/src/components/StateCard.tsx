import { Clock, Info, Lock, type LucideIcon } from 'lucide-react';
import { useId, type ReactNode } from 'react';
import { Actions, Card, IconBox } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';

/**
 * One calm card for every special state (empty, loading, offline, locked …):
 * what is going on, one sentence and the one thing that helps.
 */
const ICONS: Record<'info' | 'wait' | 'locked', LucideIcon> = { info: Info, wait: Clock, locked: Lock };

export function StateCard({ kind = 'info', title, text, note, blocked, children, live }: {
  kind?: keyof typeof ICONS; title: ReactNode; text: ReactNode; note?: ReactNode;
  /** The action that is not possible right now, with the reason in words. */
  blocked?: { label: string; /** Leave out when the card itself already says why. */ reason?: string }; children?: ReactNode;
  /** Announce the state when it appears by itself. */
  live?: boolean;
}) {
  const id = useId();
  return <Card role={live ? 'status' : undefined}>
    <div className="flex items-center gap-3"><IconBox icon={ICONS[kind]} /><h2 className="ux-h2">{title}</h2></div>
    <p id={id}>{text}</p>
    {note && <p className="ux-small">{note}</p>}
    {(blocked || children) && <Actions>{blocked && <Button disabled disabledReason={blocked.reason} aria-describedby={blocked.reason ? undefined : id}>{blocked.label}</Button>}{children}</Actions>}
  </Card>;
}
