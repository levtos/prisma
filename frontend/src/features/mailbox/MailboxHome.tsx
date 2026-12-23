import { Calendar, CalendarX } from 'lucide-react';
import { StateCard } from '@/components/StateCard';
import { ButtonLink, Card, Grid, Hero, PageHead, Row, Rows, Section, Stack } from '@/components/ui/blocks';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { fullDay, readState, readText, tomorrow, useCalendars, useDay } from './calendar';
import { openTitles, shownWord, wordLists, wordOwner } from './words';

export const HOME = '/mailbox/calendar';
const WORDS = [['vacation_pattern', 'urlaub', 'vacation'], ['sick_pattern', 'krank', 'sick'], ['absent_pattern', 'abwesend', 'absent']] as const;
const wordSummary = (patterns: string[]) => !patterns.length ? t('ux.mailbox.words.none')
  : patterns.map(pattern => t(shownWord(pattern) === pattern ? 'ux.mailbox.words.exact' : 'ux.mailbox.words.contains', { word: shownWord(pattern) })).join(' · ');

/** "Was ist morgen für ein Tag?": the answer first, then where it comes from. */
export default function MailboxHome() {
  const date = tomorrow();
  const day = useDay(date);
  const { active, config, calendars } = useCalendars();
  const owner = wordOwner(config);
  const lists = owner ? wordLists(owner) : null;
  return <>
    <PageHead title={t('ux.mailbox.title')} sub={fullDay(date)} action={<ButtonLink to={`${HOME}/day`}><Calendar size={16} aria-hidden />{t('ux.mailbox.pick')}</ButtonLink>} />
    {active.isPending ? <Spinner /> : active.error ? <Notice tone="bad">{describeError(active.error)}</Notice> : <Grid>
      <Stack>
        {!calendars.length ? <StateCard title={t('ux.calendar.none')} text={t('ux.calendar.none.text')} note={t('ux.calendar.none.note')}><ButtonLink primary to="/sources/devices?add=calendar">{t('ux.calendar.add')}</ButtonLink></StateCard>
          : <TomorrowCard day={day.data} failed={day.isError} />}
        {!!calendars.length && <Section title={t('ux.mailbox.calendars')}><Rows>{calendars.map(calendar => <Row key={calendar.id} title={calendar.name}
          icon={readState(calendar.status) === 'ok' ? Calendar : CalendarX} sub={calendar.status?.coverage?.message ?? readText(calendar.status)}
          to={`${HOME}/source?id=${encodeURIComponent(calendar.id)}`} />)}</Rows></Section>}
      </Stack>
      <Stack>
        <Section title={t('ux.mailbox.words')}>
          {!owner || !lists ? <Card><p>{t('somnus.none')}</p></Card> : <Rows>
            {WORDS.filter(([key]) => lists.keys.includes(key)).map(([key, slug, kind]) => <Row key={key} title={t(`ux.mailbox.kind.${kind}`)} sub={wordSummary(lists.lists[key])} to={`${HOME}/words/${slug}`} />)}
            {openTitles(owner).map(title => <Row key={title} title={t('ux.mailbox.assign')} sub={t('ux.mailbox.assign.sub', { word: title })} to={`${HOME}/assign?word=${encodeURIComponent(title)}`} />)}
          </Rows>}
        </Section>
        <Rows>
          <Row title={t('ux.mailbox.status')} sub={t('ux.mailbox.status.sub')} to={`${HOME}/status`} />
          <Row title={t('ux.mailbox.everything')} sub={t('ux.mailbox.everything.sub')} to={`${HOME}/all`} />
        </Rows>
      </Stack>
    </Grid>}
  </>;
}

function TomorrowCard({ day, failed }: { day: ReturnType<typeof useDay>['data']; failed: boolean }) {
  if (failed) return <Card><Notice tone="bad">{t('ux.mailbox.failed')}</Notice></Card>;
  if (!day) return <Card><Spinner /></Card>;
  if (day.status === 'known') return <Card><Hero as="h2" sub={<p>{t(`ux.mailbox.means.${day.kinds[0]}`)}</p>}>{t(`ux.mailbox.kind.${day.kinds[0]}`)}</Hero></Card>;
  if (day.status === 'unavailable') return <Card><Hero as="h2" sub={<p>{t('ux.mailbox.noRule')}</p>}>{t('ux.mailbox.unknown')}</Hero></Card>;
  return <Card note><Hero as="h2" sub={<p>{t('ux.mailbox.unknown.text')}</p>}>{t('ux.mailbox.unknown')}</Hero>
    <div className="mt-3"><ButtonLink primary to={day.source_id ? `${HOME}/source?id=${encodeURIComponent(day.source_id)}` : `${HOME}/status`}>{t('somnus.edit')}</ButtonLink></div></Card>;
}
