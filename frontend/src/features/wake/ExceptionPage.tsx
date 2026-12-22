import { useState } from 'react';
import { useNavigate } from 'react-router';
import { StateCard } from '@/components/StateCard';
import { Actions, ButtonLink, Card, PageHead, Row, Rows } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Field, Input, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { detailHref, type Detail } from '@/features/contracts/detail/useDetail';
import { t } from '@/i18n';
import { confirmSaved } from '@/lib/saved';
import { daysAgo, localDay } from '@/lib/when';
import { dayName, effectOf, useException, useExceptionEntry, type Exception } from './exception';
import { exceptionSource, type Wake } from './model';

/** One day that does not follow the rules; afterwards they count again by themselves. */
export function ExceptionPage({ detail, wake }: { detail: Detail; wake: Wake }) {
  const source = exceptionSource(wake, detail.config); const { current, pending } = useException(source, detail.now);
  return <>
    <PageHead title={t('ux.wake.day')} sub={t('ux.wake.day.sub')} />
    {!source ? <StateCard title={t('ux.wake.day.noSource')} text={t('ux.wake.day.noSource.text')}><ButtonLink primary to="/sources/devices">{t('ux.wake.day.noSource.action')}</ButtonLink></StateCard>
      : pending ? <Card><Spinner /></Card> : <DayForm detail={detail} source={source} current={current} />}
  </>;
}

type Kind = 'time' | 'skip' | 'rule';
function DayForm({ detail, source, current }: { detail: Detail; source: string; current: Exception | null }) {
  const navigate = useNavigate(); const { now } = detail; const today = localDay(now); const tomorrow = localDay(now + 86_400_000);
  const initial = { date: current?.date ?? tomorrow, kind: (current?.skip ? 'skip' : 'time') as Kind, time: current?.wake_time ?? '' };
  const [form, setForm] = useState(initial); const [tried, setTried] = useState(false); const [review, setReview] = useState(false);
  const guard = useEditorGuard(JSON.stringify(form) !== JSON.stringify(initial), () => void navigate(detailHref(detail.id, undefined, '?tab=config')), false, () => undefined);
  const entry = useExceptionEntry(source, () => { confirmSaved(); guard.finish(); });
  const kind: Kind = form.kind === 'rule' && !current ? 'time' : form.kind; const date = kind === 'rule' ? current!.date : form.date;
  const next: Exception | null = kind === 'rule' ? null : kind === 'skip' ? { date, skip: true } : { date, wake_time: form.time };
  const noDate = !form.date; const past = !noDate && form.date < today; const noTime = kind === 'time' && !form.time; const before = current?.date === date ? current : null;
  const distance = daysAgo(`${date}T12:00:00Z`, now); const busy = entry.state === 'busy'; const title = distance === -1 ? t('ux.wake.day.review.tomorrow') : distance === 0 ? t('ux.wake.day.review.today') : t('ux.wake.day.review', { day: dayName(date) });
  const check = () => { setTried(true); if (kind !== 'rule' && (noDate || past || noTime)) return; entry.reset(); setReview(true); };
  const same = JSON.stringify(before) === JSON.stringify(next);
  return <Card>
    <Field label={t('ux.wake.day.date')} errors={kind !== 'rule' && (tried && noDate || past) ? [{ code: 'date', message: t(noDate ? 'ux.wake.day.date.missing' : 'ux.wake.day.date.past') }] : []}>{props => <Input {...props} type="date" min={today} disabled={kind === 'rule'} value={date} onChange={event => setForm({ ...form, date: event.target.value })} />}</Field>
    <Field label={t('ux.wake.day.what')}>{props => <Select {...props} value={kind} onChange={event => setForm({ ...form, kind: event.target.value as Kind })}><option value="time">{t('ux.wake.day.time')}</option><option value="skip">{t('ux.wake.day.skip')}</option>{current && <option value="rule">{t('ux.wake.day.rule')}</option>}</Select>}</Field>
    {kind === 'time' && <Field label={t('ux.wake.day.at')} errors={tried && noTime ? [{ code: 'missing', message: t('ux.wake.form.missing') }] : []}>{props => <Input {...props} type="time" value={form.time} onChange={event => setForm({ ...form, time: event.target.value })} />}</Field>}
    <p className="ux-small">{t(kind === 'time' ? 'ux.wake.day.hint' : kind === 'skip' ? 'ux.wake.day.hint.skip' : 'ux.wake.day.hint.rule')}</p>
    {current && kind !== 'rule' && current.date !== form.date && <p className="text-warn">{t('ux.wake.day.replaces', { day: dayName(current.date), what: effectOf(current) })}</p>}
    <Actions><Button onClick={() => guard.requestClose()}>{t('ux.set.cancel')}</Button><Button variant="primary" onClick={check}>{t('ux.set.check')}</Button></Actions>
    {review && <Dialog open onOpenChange={open => !open && !busy && setReview(false)} title={title} footer={same ? <Button onClick={() => setReview(false)}>{t('ux.save.back')}</Button> : <><Button disabled={busy} onClick={() => setReview(false)}>{t('ux.set.cancel')}</Button>
      {entry.state === 'unclear' ? <Button variant="primary" onClick={() => void entry.check()}>{t('ux.save.unclear.check')}</Button> : <Button variant="primary" disabled={busy} onClick={() => void (entry.state === 'missing' ? entry.again() : entry.send(next))}>{t(kind === 'time' ? 'ux.wake.day.save' : 'ux.save.now')}</Button>}</>}>
      <div className="space-y-3">{same ? <p>{t('ux.wake.day.same')}</p> : <Rows><Row title={[dayName(date), [effectOf(before), effectOf(next)].join(' → ')].join(' · ')} sub={next ? t('ux.wake.day.after') : undefined} /></Rows>}
        {current && !before && next && <p className="ux-small">{t('ux.wake.day.replaces', { day: dayName(current.date), what: effectOf(current) })}</p>}
        {entry.state === 'failed' && <Notice tone="bad">{entry.message}</Notice>}{entry.state === 'unclear' && <Notice tone="warn">{t('ux.wake.day.unclear')}</Notice>}{entry.state === 'missing' && <Notice tone="warn">{t('ux.save.notSaved')}</Notice>}</div>
    </Dialog>}
    {guard.confirmation}
  </Card>;
}
