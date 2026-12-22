import { useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { Actions, ButtonLink, Card, Grid, Hero, Row, Rows, Section, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { useNeeds } from '@/features/attention/useNeeds';
import { useSave } from '@/features/authoring/useSave';
import { detailHref, type Detail } from '@/features/contracts/detail/useDetail';
import { t } from '@/i18n';
import { clockOf, daysAgo } from '@/lib/when';
import { dayName, effectOf, useException } from './exception';
import { exceptionSource, planned, readSignals, signalsOf, wakeOf, withSettings, type Signal, type Wake } from './model';

/** Next waking, own times and the signs of being awake. */
export function WakePlanView({ detail, onMore }: { detail: Detail; onMore: () => void }) {
  const wake = wakeOf(detail)!; const [importing, setImporting] = useState(false);
  return <Stack>
    <NextWake detail={detail} onImport={() => setImporting(true)} />
    <Grid><Times detail={detail} wake={wake} /><Signs detail={detail} wake={wake} /></Grid>
    <Rows><Row title={t('ux.wake.general')} sub={t('ux.wake.general.sub')} to={detailHref(detail.id, 'general')} /><Row title={t('ux.contract.more')} sub={t('ux.contract.more.sub')} onClick={onMore} /></Rows>
    {importing && <ImportDialog detail={detail} onClose={() => setImporting(false)} />}
  </Stack>;
}

function NextWake({ detail, onImport }: { detail: Detail; onImport: () => void }) {
  const next = planned(detail); const { needs } = useNeeds(); const need = next.plan && needs.some(item => item.affects.includes(next.plan!.name));
  const calendar = next.reasons.some(reason => reason.code === 'calendar_coverage_missing'); const tomorrow = !!next.date && daysAgo(`${next.date}T12:00:00Z`, detail.now) === -1;
  const why = next.unknown ? t(calendar ? tomorrow ? 'ux.wake.noCalendar.tomorrow' : 'ux.wake.noCalendar' : 'ux.wake.noValue') : next.why;
  const reason = need ? `/attention?contract=${encodeURIComponent(next.plan!.id)}` : detailHref(next.plan?.id ?? detail.id, undefined, '?why=1');
  return <Card>
    <Hero as="h2" sub={why || undefined}>{next.title}</Hero>
    {next.floor && <p className="ux-small">{[t('wake.floor.current', { time: clockOf(next.floor.at) }), t(`wake.floor.${next.floor.source}`)].join(' ')}</p>}
    <div><TextLink to={reason}>{t('ux.sleep.why')}</TextLink></div>
    <Actions><ButtonLink primary to={detailHref(detail.id, 'rules')}>{t('ux.wake.edit')}</ButtonLink><Button onClick={onImport}>{t('ux.wake.import')}</Button></Actions>
  </Card>;
}

function Times({ detail, wake }: { detail: Detail; wake: Wake }) {
  const { current } = useException(exceptionSource(wake, detail.config), detail.now);
  return <Section title={t('ux.wake.times')}><Rows>
    <Row title={t('ux.wake.day')} sub={current ? `${dayName(current.date)} · ${effectOf(current)}` : undefined} to={detailHref(detail.id, 'day')} />
    <Row title={t('ux.wake.calendar')} to="/mailbox/calendar" />
    <Row title={t('ux.wake.freeTimes')} to={detailHref(detail.id, 'rules')} />
  </Rows></Section>;
}

function Signs({ detail, wake }: { detail: Detail; wake: Wake }) {
  const { review, dialog } = useSave(() => undefined);
  const toggle = (signal: Signal) => { const name = t(`ux.wake.signal.${signal.key}`); review({ base: detail.config, config: withSettings(detail.config, wake, { [signal.flag]: !signal.on }), lines: [{ label: name, text: t('ux.diff.fromTo', { before: t(signal.on ? 'ux.diff.on' : 'ux.diff.off'), after: t(signal.on ? 'ux.diff.off' : 'ux.diff.on') }) }], title: t(signal.on ? 'ux.wake.signal.turnOff' : 'ux.wake.signal.turnOn', { name }) }); };
  return <Section title={t('ux.wake.signs')}>
    <Rows>{signalsOf(wake, detail.config).map(signal => { const name = t(`ux.wake.signal.${signal.key}`); const state = t(signal.on ? 'ux.diff.on' : 'ux.diff.off'); const sub = signal.ref ? signal.name : t('ux.wake.signal.none');
      return <Row key={signal.key} title={name} sub={sub} value={state} {...(signal.ref || signal.on ? { onClick: () => toggle(signal), label: t('ux.wake.signal.label', { name, sub, state }) } : {})} />; })}</Rows>
    {dialog}
  </Section>;
}

/** Only the button opens the file selection; a wrong file changes nothing. */
function ImportDialog({ detail, onClose }: { detail: Detail; onClose: () => void }) {
  const input = useRef<HTMLInputElement>(null); const navigate = useNavigate(); const [wrong, setWrong] = useState(false);
  const read = async (file: File | undefined) => {
    if (!file) return;
    const links = file.size > 4096 ? null : readSignals(await file.text(), detail.config);
    if (!links) { setWrong(true); return; }
    void navigate(detailHref(detail.id, 'signals'), { state: { links } });
  };
  return <Dialog open onOpenChange={open => !open && onClose()} title={t(wrong ? 'ux.wake.file.wrong' : 'ux.wake.import')} footer={<><Button onClick={onClose}>{t('ux.set.cancel')}</Button><Button variant="primary" onClick={() => input.current?.click()}>{t('ux.wake.file.choose')}</Button></>}>
    <p role={wrong ? 'alert' : undefined} className={wrong ? 'text-warn' : undefined}>{t(wrong ? 'ux.wake.file.wrong.text' : 'ux.wake.file.text')}</p>
    <input ref={input} type="file" accept=".json" className="sr-only" tabIndex={-1} aria-hidden="true" onChange={event => { const file = event.target.files?.[0]; event.target.value = ''; void read(file); }} />
  </Dialog>;
}
