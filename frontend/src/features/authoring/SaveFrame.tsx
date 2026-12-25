import type { ReactNode } from 'react';
import { ChangeRows } from '@/components/FieldChanges';
import type { ChangeLine } from '@/components/changeLines';
import { StateCard } from '@/components/StateCard';
import { Button } from '@/components/ui/button';
import { ButtonLink, Hero } from '@/components/ui/blocks';
import { Dialog } from '@/components/ui/dialog';
import { Notice } from '@/components/ui/layout';
import { t } from '@/i18n';
import { ApiError } from '@/lib/api';
import { uncertainSave } from '@/lib/save-job';
import { clockOf } from '@/lib/when';

/** What a save dialog can be about. Only "ready" offers the save itself. */
export type SaveState = 'checking' | 'ready' | 'saving' | 'same' | 'conflict' | 'unclear' | 'locked' | 'blocked';

/** Which special state a failed request stands for; null is an ordinary error message. */
export const stateOfError = (error: unknown, saving: boolean): SaveState | null =>
  saving && uncertainSave(error) ? 'unclear'
    : !(error instanceof ApiError) ? null
      : error.status === 409 ? 'conflict' : error.kind === 'auth' ? 'locked' : null;

/**
 * The one preview before every save (UX §3.3): only differences, what else they
 * touch, and one clear decision. Going back always keeps the input.
 */
export function SaveFrame({ state, title, sub, lines, affected = [], affectedCount = affected.length, since, action, danger, job, children, note, onBack, onSave, onCompare, onCheck }: {
  state: SaveState; title?: ReactNode; sub?: ReactNode; lines: ChangeLine[];
  affected?: string[]; affectedCount?: number;
  /** When the save was sent. */
  since?: number;
  action?: string; danger?: boolean;
  /** The save runs as a job that has its own line on the jobs page. */
  job?: boolean; children?: ReactNode; note?: ReactNode;
  onBack: () => void; onSave: () => void; onCompare?: () => void; onCheck?: () => void;
}) {
  const name = typeof sub === 'string' ? sub : '';
  const back = <Button disabled={state === 'saving'} onClick={onBack}>{t('ux.save.back')}</Button>;
  const frame = (heading: ReactNode, text: ReactNode, body: ReactNode, footer: ReactNode) =>
    <Dialog open onOpenChange={open => !open && state !== 'saving' && onBack()} title={heading} description={text} footer={footer}><div className="space-y-4">{body}</div></Dialog>;
  if (state === 'same') return frame(title ?? t('ux.save.title'), sub, <Hero sub={t('ux.save.same.sub')}>{t('ux.save.same')}</Hero>, back);
  if (state === 'locked') return frame(title ?? t('ux.save.title'), sub, <StateCard kind="locked" title={t('ux.save.locked')} text={t('ux.save.locked.text')} note={t('ux.save.locked.note')} blocked={{ label: t('ux.save.locked.action') }}><ButtonLink primary to="/settings/keys">{t('ux.save.locked.open')}</ButtonLink></StateCard>, back);
  if (state === 'conflict') return frame(t('ux.save.conflict'), t('ux.save.conflict.sub'), <p id="save-conflict" className="text-warn" role="alert">{t('ux.save.conflict.text', { name })}</p>, <>
    {onCompare && <Button variant="primary" onClick={onCompare}>{t('ux.save.conflict.compare')}</Button>}<Button disabled aria-describedby="save-conflict">{t('ux.save.conflict.apply')}</Button>{back}</>);
  if (state === 'unclear') return frame(t('ux.save.unclear'), t('ux.save.unclear.sub', { time: clockOf(since ?? Date.now()) }), <><Hero sub={t('ux.save.unclear.text')}>{t('ux.save.unclear.hero')}</Hero>{note && <p role="status">{note}</p>}</>, <Button variant="primary" onClick={onCheck}>{t('ux.save.unclear.check')}</Button>);
  return frame(title ?? t('ux.save.title'), sub, <>
    {state === 'checking' && <p role="status">{t('ux.save.checking')}</p>}
    <ChangeRows lines={lines} />
    {!lines.length && children}
    {lines.length > 0 && state !== 'checking' && state !== 'blocked' && <p>{t('ux.save.applies')}</p>}
    {affected.length > 0 && <p className="ux-small">{t(affectedCount > affected.length ? 'ux.save.affectedMore' : 'ux.save.affected', { names: affected.join(', '), count: affectedCount - affected.length })}</p>}
    {lines.length > 0 && children}
    {note && <Notice tone="bad">{note}</Notice>}
    {state === 'saving' && since !== undefined && <StateCard live kind="wait" title={t('ux.save.waiting')} text={t('ux.save.waiting.text', { time: clockOf(since) })} note={t('ux.save.waiting.note')}>{job && <ButtonLink primary to="/jobs">{t('ux.save.waiting.open')}</ButtonLink>}</StateCard>}
  </>, <>{back}<Button variant={danger ? 'danger' : 'primary'} disabled={state !== 'ready'} onClick={onSave}>{state === 'saving' ? t('ux.save.saving') : state === 'checking' ? t('ux.save.checkingAction') : action ?? t('ux.save.now')}</Button></>);
}
