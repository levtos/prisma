import { useState } from 'react';
import { ButtonLink, Card, Pill, Row, Rows, Section, Stack, TextButton, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Spinner } from '@/components/ui/layout';
import { hasTranslation, t } from '@/i18n';
import { formatTime } from '@/lib/format';
import { historyPoints } from '../historyModel';
import { useHistoryWindow } from '../historyWindow';
import { MiniHistory } from '../MiniHistory';
import { causeOf, momentLabel, seriesNames, seriesTitle, stretches, useCauses, useRecorded, windowStart, type Stretch } from './changes';
import { useDays } from './DaysPage';
import { detailHref, type Detail } from './useDetail';

const SHOWN = 12;

export function PeriodPills({ window, children }: { window: ReturnType<typeof useHistoryWindow>; children?: React.ReactNode }) {
  return <div className="ux-actions"><span role="group" aria-label={t('ux.history.period')} className="contents">
    <Pill pressed={window.hours === 24} onClick={() => window.select(24)}>{t('ux.history.day')}</Pill>
    <Pill pressed={window.hours === 168} onClick={() => window.select(168)}>{t('ux.history.week')}</Pill>
  </span>{children}</div>;
}

/** What the answer was before: the core values first, everything else on request (UX §5.2). */
export function HistoryView({ detail }: { detail: Detail }) {
  const window = useHistoryWindow(); const [more, setMore] = useState(false); const [all, setAll] = useState<string[]>([]);
  const [chosen, setChosen] = useState<{ name: string; start: number } | null>(null);
  const until = Math.max(window.until, Date.parse(detail.envelope?.published_at ?? '') || 0); const since = until - window.hours * 3_600_000;
  const recorded = useRecorded(detail.id, detail.envelope, window.since, window.until);
  const names = seriesNames(detail); const shown = more ? [...names.core, ...names.more] : names.core;
  const series = shown.map(name => ({ name, numeric: detail.fields[name]?.type === 'number', parts: stretches(recorded.rows, recorded.gaps, detail, name, since, until) }));
  const first = series.find(row => row.name === chosen?.name) ?? series[0];
  const selected = first?.parts.find(part => part.start === chosen?.start) ?? first?.parts.at(-1);
  const older = useDays(detail.id, 'year').data?.condensed_until;
  const before = selected && first ? first.parts[first.parts.indexOf(selected) - 1] : undefined;
  return <Stack>
    <PeriodPills window={window}><ButtonLink to={detailHref(detail.id, 'changes')}>{t('ux.history.list')}</ButtonLink></PeriodPills>
    <Card>
      <p className="ux-small">{windowStart(since, detail.now)}</p>
      {recorded.pending ? <Spinner /> : recorded.failed ? <div role="alert"><p>{t('ux.history.failed')}</p><Button className="mt-2" onClick={recorded.retry}>{t('ux.history.retry')}</Button></div>
        : series.every(row => !row.parts.length) ? <p>{t('ux.history.none')}</p>
          : series.map(({ name, numeric, parts }) => <section key={name} aria-label={seriesTitle(detail, name)}>
            {numeric ? <MiniHistory name={name} contractTypeId={detail.asked.typeId} schema={detail.fields[name]} since={since} until={until} now={until} stale={detail.stale} current={detail.envelope?.fields[name]} points={historyPoints(recorded.rows, detail.id, name, undefined, recorded.gaps)} /> : <>
              <h3 className="ux-h3 mb-2">{seriesTitle(detail, name)}</h3>
              <div className="ux-actions">
                {parts.length > SHOWN && !all.includes(name) && <TextButton onClick={() => setAll([...all, name])}>{t('ux.history.older', { count: parts.length - SHOWN })}</TextButton>}
                {(all.includes(name) ? parts : parts.slice(-SHOWN)).map(part => <button key={part.start} type="button" className="ux-pill" aria-pressed={part === selected && name === first?.name} onClick={() => setChosen({ name, start: part.start })}
                  aria-label={t('ux.history.series', { name: seriesTitle(detail, name), value: part.text, from: momentLabel(part.start, detail.now), to: momentLabel(part.end, detail.now) })}>{part.text}</button>)}
                {!parts.length && <p className="ux-small">{t('ux.history.none')}</p>}
              </div></>}
          </section>)}
      {names.more.length > 0 && <div><TextButton aria-expanded={more} onClick={() => setMore(value => !value)}>{t(more ? 'ux.history.less' : 'ux.history.more')}</TextButton></div>}
    </Card>
    {selected && first && !first.numeric && <Section title={t('ux.history.chosen')}><Chosen part={selected} before={before} detail={detail} /></Section>}
    {older && <p><TextLink to={detailHref(detail.id, 'days')}>{t('ux.days.link', { day: formatTime(older).slice(0, 10) })}</TextLink></p>}
  </Stack>;
}

/** Inside a sentence "Offen" becomes "offen"; names, times and nouns keep their capitals. */
const soft = (text: string, detail: Detail) => /^opening/.test(detail.asked.typeId) && !/\d/.test(text) ? text.charAt(0).toLocaleLowerCase('de') + text.slice(1) : text;

function Chosen({ part, before, detail }: { part: Stretch; before?: Stretch; detail: Detail }) {
  const causes = useCauses([part], detail); const cause = part.gap ? undefined : causeOf(part, causes, detail);
  const time = momentLabel(part.start, detail.now); const sleeping = hasTranslation(`ux.sleep.${String(part.value)}`) && detail.asked.typeId.startsWith('sleep.');
  const was = before && (/^opening/.test(detail.asked.typeId) ? soft(before.text, detail) : `: ${before.text}`);
  return <Rows><Row title={sleeping && part.current && !part.gap ? t('ux.history.then', { time, value: t(`ux.sleep.${String(part.value)}`) }) : part.gap ? t('ux.history.range', { from: time, to: momentLabel(part.end, detail.now) }) : t(part.current ? 'ux.history.now' : 'ux.history.then', { time, value: part.current ? soft(part.text, detail) : part.text })}
    sub={part.gap ? t('ux.history.gapSub') : before ? cause ? t('ux.history.beforeCause', { value: was!, cause: cause.name }).replace(' :', ':') : `${t('ux.history.before', { value: was! }).replace(' :', ':')} · ${t('ux.history.noCause')}` : t('ux.history.firstSub')} to={cause?.to} /></Rows>;
}

/** The same history as a list of changes, for reading and for screen readers. */
export function ChangeList({ detail }: { detail: Detail }) {
  const window = useHistoryWindow(); const recorded = useRecorded(detail.id, detail.envelope, window.since, window.until);
  const until = Math.max(window.until, Date.parse(detail.envelope?.published_at ?? '') || 0); const since = until - window.hours * 3_600_000;
  const series = seriesNames(detail).core.map(name => ({ name, parts: stretches(recorded.rows, recorded.gaps, detail, name, since, until) }));
  const causes = useCauses(series.flatMap(row => row.parts).slice(-40), detail);
  return <Stack>
    <PeriodPills window={window} />
    {recorded.pending ? <Card><Spinner /></Card> : recorded.failed ? <Card role="alert"><p>{t('ux.history.failed')}</p><div><Button onClick={recorded.retry}>{t('ux.history.retry')}</Button></div></Card>
      : series.map(({ name, parts }) => {
        const list = parts.map((part, index) => ({ part, before: parts[index - 1], known: parts.slice(0, index).filter(item => !item.gap).at(-1) })).reverse();
        const body = parts.length ? <Rows>{list.map(({ part, before, known }) => {
          const cause = causeOf(part, causes, detail); const time = momentLabel(part.start, detail.now);
          if (part.gap) return <Row key={part.start} title={part.current ? t('ux.history.openGap', { from: time }) : t('ux.history.range', { from: time.replace(/ Uhr$/, ''), to: momentLabel(part.end, detail.now) })} sub={t('ux.history.gapSub')} />;
          // The same answer before and after a gap is no change; the gap has its own line.
          if (before?.gap && known?.text === part.text) return null;
          return known ? <Row key={part.start} title={t('ux.history.change', { time, before: known.text, after: part.text })} sub={cause?.name ?? t('ux.history.noCause')} to={cause?.to} /> : <Row key={part.start} title={t('ux.history.first', { time, value: part.text })} sub={t('ux.history.firstSub')} />;
        })}</Rows> : <Card>{t('ux.history.none')}</Card>;
        return series.length > 1 ? <Section key={name} title={seriesTitle(detail, name)}>{body}</Section> : <div key={name}>{body}</div>;
      })}
  </Stack>;
}
