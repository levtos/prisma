import { useState } from 'react';
import { StateCard } from '@/components/StateCard';
import { Actions, Card, Hero, PageHead, Row, Rows } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Notice } from '@/components/ui/layout';
import { str } from '@/features/authoring/model';
import { t } from '@/i18n';
import { clockOf, spanOf } from '@/lib/when';
import { useCommand } from './command';
import { flowOf } from './sleep';
import type { Detail } from './useDetail';

/** What the machine sets as new end when the time starts again (45 minutes). */
const EXTENSION = 45 * 60_000;

/** The time before sleeping. Start and end come from the server, so a restart changes nothing. */
export function BedtimePage({ detail }: { detail: Detail }) {
  const { now, envelope } = detail; const flow = flowOf(detail); const fields = envelope?.fields ?? {}; const [asking, setAsking] = useState(false);
  const command = useCommand(flow ?? detail.id, 'start_pre_sleep');
  const running = detail.asked.known && fields.value?.value === 'pre_sleep' && !detail.stale;
  const time = (name: string) => { const at = Date.parse(str(fields[name]?.value)); return ['valid', 'held'].includes(fields[name]?.status ?? '') && Number.isFinite(at) ? at : null; };
  const end = time('deadline_at'); const start = time('episode_started_at') ?? time('since_at');
  const times = start !== null && end !== null ? t('ux.bed.times', { from: clockOf(start), to: clockOf(end) }) : start !== null ? t('ux.bed.began', { from: clockOf(start) }) : undefined;
  const close = () => { setAsking(false); command.reset(); };
  return <>
    <PageHead title={t('ux.bed.title')} sub={t('ux.bed.now', { time: clockOf(now) })} />
    {!envelope || !detail.asked.known ? <StateCard title={t('ux.sleep.unknown')} text={t('ux.bed.noEnd')} /> : !running ? <Card><Hero as="h2" sub={t('ux.bed.idle.sub')}>{t('ux.bed.idle')}</Hero></Card>
      : <Card><Hero as="h2" sub={times}>{end === null ? t('ux.bed.noEnd') : end <= now ? t('ux.bed.over') : t('ux.bed.left', { span: spanOf(end - now) })}</Hero>
        {command.state === 'done' && <p role="status" className="text-ok">{t('ux.bed.done')}</p>}
        <Actions><Button variant="primary" disabled={!flow} onClick={() => { command.reset(); setAsking(true); }}>{t('ux.bed.extend')}</Button></Actions></Card>}
    {asking && command.state !== 'done' && <Dialog open onOpenChange={open => !open && command.state !== 'busy' && close()} title={t('ux.bed.ask')} footer={<><Button disabled={command.state === 'busy'} onClick={close}>{t('ux.set.cancel')}</Button>
      {command.state === 'unclear' ? <Button variant="primary" onClick={() => void command.check()}>{t('ux.bed.check')}</Button> : <Button variant="primary" disabled={command.state === 'busy' || command.state === 'rejected'} onClick={() => void command.send()}>{t('ux.bed.now.extend')}</Button>}</>}>
      <div className="space-y-3"><Rows><Row title={end !== null ? t('ux.bed.line', { old: clockOf(end), new: clockOf(now + EXTENSION) }) : t('ux.bed.extend')} sub={start !== null ? t('ux.bed.keep', { from: clockOf(start) }) : undefined} /></Rows>
        {['rejected', 'unclear', 'failed'].includes(command.state) && <Notice tone={command.state === 'unclear' ? 'warn' : 'bad'}>{t(`ux.bed.${command.state}`)}</Notice>}</div>
    </Dialog>}
  </>;
}
