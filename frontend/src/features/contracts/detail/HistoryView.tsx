import { useState } from 'react';
import { ButtonLink, Card, Pill, Row, Rows, Section, Stack, TextButton, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Spinner } from '@/components/ui/layout';
import { hasTranslation, t } from '@/i18n';
import { formatTime } from '@/lib/format';
import { clockOf, daysAgo, sinceText } from '@/lib/when';
import { seriesPoints } from '../historyChanges';
import { useHistoryWindow, windowBounds } from '../historyWindow';
import { MiniHistory } from '../MiniHistory';
import { briefText, causeOf, entries, gapText, momentLabel, seriesNames, seriesTitle, stretches, useRecorded, windowText, type Stretch } from './changes';
import { useDays } from './DaysPage';
import { detailHref, type Detail } from './useDetail';

const SHOWN = 12;

export function PeriodPills({ window, children }: { window: ReturnType<typeof useHistoryWindow>; children?: React.ReactNode }) {
  return <div className="ux-actions"><span role="group" aria-label={t('ux.history.period')} className="contents">
    <Pill pressed={window.hours === 24} onClick={() => window.select(24)}>{t('ux.history.day')}</Pill>
    <Pill pressed={window.hours === 168} onClick={() => window.select(168)}>{t('ux.history.week')}</Pill>
  </span>{children}</div>;
}

const failureStart = (at: number) => daysAgo(at, Date.now()) === 0 ? `${clockOf(at)} Uhr` : sinceText(at, Date.now());
/** Loading, a way out of a long wait, and what to do when it failed. */
export function HistoryStatus({ recorded, children }: { recorded: ReturnType<typeof useRecorded>; children: React.ReactNode }) {
  if (recorded.pending) return <div><Spinner label={recorded.slow ? t('ux.history.slow') : undefined} />{recorded.slow && <Button onClick={recorded.stop}>{t('ux.history.stop')}</Button>}</div>;
  if (recorded.stopped && !recorded.changes || recorded.failed) return <div role={recorded.failed ? 'alert' : undefined}>
    <p>{recorded.failed ? [t('ux.history.failed', { since: failureStart(recorded.failedSince) }), recorded.safe && t('ux.history.safe')].filter(Boolean).join(' ') : t('ux.history.stopped')}</p>
    <Button className="mt-2" disabled={recorded.fetching} onClick={recorded.retry}>{t(recorded.fetching ? 'ux.history.retrying' : 'ux.history.retry')}</Button></div>;
  return children;
}
/** Says what a long history leaves out, only when it does. */
function Shortened({ recorded, name, now }: { recorded: ReturnType<typeof useRecorded>; name: string; now: number }) {
  const field = recorded.changes?.fields[name];
  if (!field?.thinned && !field?.complete_from) return null;
  return <p className="ux-small">{field.thinned ? t('ux.history.thinned') : t('ux.history.completeFrom', { when: momentLabel(Date.parse(field.complete_from!), now) })}</p>;
}

/** What the answer was before: the core values first, everything else on request (UX §5.2). */
export function HistoryView({ detail }: { detail: Detail }) {
  const window = useHistoryWindow(); const [more, setMore] = useState(false); const [all, setAll] = useState<string[]>([]);
  const [chosen, setChosen] = useState<{ name: string; start: number } | null>(null);
  const recorded = useRecorded(detail.id, detail.envelope, { hours: window.hours }); const { since, until } = windowBounds(recorded.changes?.until, window.hours, detail.now);
  const names = seriesNames(detail); const shown = more ? [...names.core, ...names.more] : names.core;
  const series = shown.map(name => ({ name, numeric: detail.fields[name]?.type === 'number', parts: stretches(recorded.changes, detail, name, since, until) }));
  const first = series.find(row => row.name === chosen?.name) ?? series[0];
  const selected = first?.parts.find(part => part.start === chosen?.start) ?? first?.parts.at(-1);
  const older = useDays(detail.id, 'year').data?.condensed_until;
  const before = selected && first ? first.parts.slice(0, first.parts.indexOf(selected)).filter(part => !part.gap).at(-1) : undefined;
  return <Stack>
    <PeriodPills window={window}><ButtonLink to={detailHref(detail.id, 'changes')}>{t('ux.history.list')}</ButtonLink></PeriodPills>
    <Card>
      {recorded.changes && <p className="ux-small">{windowText(since, detail.now)}</p>}
      <HistoryStatus recorded={recorded}>{series.every(row => !row.parts.length) ? <p>{t('ux.history.none')}</p>
        : series.map(({ name, numeric, parts }) => <section key={name} aria-label={seriesTitle(detail, name)}>
          {numeric ? <MiniHistory name={name} contractTypeId={detail.asked.typeId} schema={detail.fields[name]} since={since} until={until} now={until} stale={detail.stale} current={detail.envelope?.fields[name]} points={seriesPoints(recorded.changes, name)} /> : <>
            <h3 className="ux-h3 mb-2">{seriesTitle(detail, name)}</h3>
            <div className="ux-actions">
              {parts.length > SHOWN && !all.includes(name) && <TextButton onClick={() => setAll([...all, name])}>{t('ux.history.older', { count: parts.length - SHOWN })}</TextButton>}
              {(all.includes(name) ? parts : parts.slice(-SHOWN)).map(part => <button key={part.start} type="button" className="ux-pill" aria-pressed={part === selected && name === first?.name} onClick={() => setChosen({ name, start: part.start })}
                aria-label={t('ux.history.series', { name: seriesTitle(detail, name), value: part.text, from: momentLabel(part.start, detail.now), to: momentLabel(part.end, detail.now) })}>{[part.text, briefText(part)].filter(Boolean).join(' · ')}</button>)}
              {!parts.length && <p className="ux-small">{t('ux.history.none')}</p>}
            </div></>}
          <Shortened recorded={recorded} name={name} now={detail.now} />
        </section>)}</HistoryStatus>
      {recorded.changes && names.more.length > 0 && <div><TextButton aria-expanded={more} onClick={() => setMore(value => !value)}>{t(more ? 'ux.history.less' : 'ux.history.more')}</TextButton></div>}
    </Card>
    {selected && first && !first.numeric && <Section title={t('ux.history.chosen')}><Chosen part={selected} before={before} detail={detail} /></Section>}
    {older && recorded.changes && <p><TextLink to={detailHref(detail.id, 'days')}>{t('ux.days.link', { day: formatTime(older).slice(0, 10) })}</TextLink></p>}
  </Stack>;
}

/** Inside a sentence "Offen" becomes "offen"; names, times and nouns keep their capitals. */
const soft = (text: string, detail: Detail) => /^opening/.test(detail.asked.typeId) && !/\d/.test(text) ? text.charAt(0).toLocaleLowerCase('de') + text.slice(1) : text;

/** The line below an entry: how long it lasted and what brought it about. */
function origin(part: Stretch, detail: Detail) {
  const cause = causeOf(part, detail);
  // An answer that arrived a moment ago: its cause is on the way.
  return { to: cause?.to, text: [briefText(part), cause?.text ?? (part.causes === undefined && part.current ? null : t('ux.history.noCause'))].filter(Boolean).join(' · ') };
}

function Chosen({ part, before, detail }: { part: Stretch; before?: Stretch; detail: Detail }) {
  const time = momentLabel(part.start, detail.now); const sleeping = hasTranslation(`ux.sleep.${String(part.value)}`) && detail.asked.typeId.startsWith('sleep.');
  if (part.gap) return <Rows><Row title={rangeText(part, detail.now)} sub={gapText(part)} /></Rows>;
  const was = before && t('ux.history.before', { value: /^opening/.test(detail.asked.typeId) ? soft(before.text, detail) : `: ${before.text}` }).replace(' :', ':'); const from = origin(part, detail);
  return <Rows><Row title={sleeping && part.current ? t('ux.history.then', { time, value: t(`ux.sleep.${String(part.value)}`) }) : t(part.current ? 'ux.history.now' : 'ux.history.then', { time, value: part.current ? soft(part.text, detail) : part.text })}
    sub={before ? [was, from.text].filter(Boolean).join(' · ') : firstText(part)} to={before ? from.to : undefined} /></Rows>;
}
const firstText = (part: Stretch) => t(part.cut ? 'ux.history.already' : 'ux.history.firstSub');
const rangeText = (part: Stretch, now: number) => { const time = momentLabel(part.start, now); return part.current ? t('ux.history.openGap', { from: time }) : t('ux.history.range', { from: time.replace(/ Uhr$/, ''), to: momentLabel(part.end, now) }); };

const LISTED = 50;
/** The same history as a list of changes, for reading and for screen readers. */
export function ChangeList({ detail }: { detail: Detail }) {
  const window = useHistoryWindow(); const [shown, setShown] = useState<Record<string, number>>({});
  const recorded = useRecorded(detail.id, detail.envelope, { hours: window.hours }); const { since, until } = windowBounds(recorded.changes?.until, window.hours, detail.now);
  const series = seriesNames(detail).core.map(name => ({ name, list: entries(stretches(recorded.changes, detail, name, since, until)).reverse() }));
  return <Stack>
    <PeriodPills window={window} />
    {!recorded.changes ? <Card><HistoryStatus recorded={recorded}>{null}</HistoryStatus></Card>
      : series.map(({ name, list }) => {
        const count = shown[name] ?? LISTED;
        const body = <>
          {list.length ? <Rows>{list.slice(0, count).map(({ part, before, kind }) => {
            const time = momentLabel(part.start, detail.now); const key = `${part.start}-${kind}`;
            if (kind === 'gap') return <Row key={key} title={rangeText(part, detail.now)} sub={gapText(part)} />;
            if (kind === 'first') return <Row key={key} title={t('ux.history.first', { time, value: part.text })} sub={firstText(part)} />;
            const from = origin(part, detail);
            return <Row key={key} title={kind === 'brief' ? t('ux.history.first', { time, value: part.text }) : t('ux.history.change', { time, before: before!.text, after: part.text })} sub={from.text || undefined} to={from.to} />;
          })}</Rows> : <Card>{t('ux.history.none')}</Card>}
          {list.length > count && <div><TextButton onClick={() => setShown({ ...shown, [name]: count + LISTED })}>{t('ux.history.older', { count: list.length - count })}</TextButton></div>}
          <Shortened recorded={recorded} name={name} now={detail.now} />
        </>;
        return series.length > 1 ? <Section key={name} title={seriesTitle(detail, name)}>{body}</Section> : <div key={name} className="grid gap-3">{body}</div>;
      })}
  </Stack>;
}
