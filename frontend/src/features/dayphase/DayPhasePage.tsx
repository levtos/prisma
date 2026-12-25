import { CircleHelp, DoorOpen, House, Moon } from 'lucide-react';
import { useLocation, useSearchParams } from 'react-router';
import { Actions, BackLink, ButtonLink, Card, Grid, Hero, PageHead, Pill, Row, Rows, Section, Stack, TextLink } from '@/components/ui/blocks';
import { Field, Input } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { DayActions, DayCard, PhaseRows, SunBlock, UnknownPhase, withContract } from './blocks';
import { SEASON_DAYS, clockChanges, dayName, longDay, validDate } from './dates';
import { DayLegend, MiniDayBar } from './DayBar';
import { EditTimes } from './EditTimes';
import { clockOf } from './model';
import { personText } from './people';
import { useDayContract, useDayPlan, useToday } from './useDay';
import { YearPreview } from './YearPreview';

const localToday = () => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Berlin' }).format(Date.now());

function TodayPage() {
  return <><PageHead title={t('ux.day.question')} sub={longDay(localToday())} /><Stack>
    <DayCard />
    <Grid><SunBlock /><div className="max-[900px]:order-first"><DayActions /></div></Grid>
  </Stack></>;
}

const STATE_ICON = { home: House, away: DoorOpen, asleep: Moon, unknown: CircleHelp } as const;
/** The state of every figure in words; a line leads to the answer it comes from. */
function People() {
  const { people } = useToday();
  return <><BackLink to="/day-phase">{t('ux.day.card')}</BackLink><PageHead title={t('ux.people.title')} sub={t('ux.people.hint')} /><Stack>
    <DayCard />
    {people.length > 0 ? <Rows>{people.map(person => <Row key={person.id} icon={STATE_ICON[person.state]} title={personText(person)} to={`/contracts/view/${encodeURIComponent(person.contractId)}`} />)}</Rows> : <Card><p>{t('ux.people.none')}</p></Card>}
  </Stack></>;
}

function AllPhases() {
  const today = useToday();
  if (today.contract.own) return <><BackLink to={withContract('/day-phase', today)}>{t('ux.day.card')}</BackLink><PageHead title={t('ux.day.own.all')} sub={t('ux.day.own.allHint')} />
    {today.loading ? <Card><Spinner /></Card> : today.days.length ? <Stack>{today.days.map(day => <Section key={day.date} title={longDay(day.date)}><PhaseRows plan={day} selected={day.date === today.plan?.date ? today.index : undefined} /></Section>)}</Stack> : <UnknownPhase today={today} />}</>;
  return <><BackLink to="/day-phase">{t('ux.day.card')}</BackLink><PageHead title={t('ux.day.all')} sub={t('ux.day.allHint')} />
    {today.loading ? <Card><Spinner /></Card> : today.error ? <Notice tone="bad">{describeError(today.error)}</Notice> : today.plan ? <PhaseRows plan={today.plan} selected={today.index} link /> : <UnknownPhase today={today} />}</>;
}

function OtherDay() {
  const [params, setParams] = useSearchParams();
  const { saved, loading } = useDayContract();
  const asked = params.get('date');
  const date = validDate(asked) ? asked : localToday();
  const year = Number(date.slice(0, 4));
  const plan = useDayPlan(date, saved, { enabled: !loading, keep: true });
  const choose = (next: string) => setParams({ date: next }, { replace: true });
  const data = plan.data?.available ? plan.data : undefined;
  const days = [...SEASON_DAYS.map(day => `${year}-${day}`), ...clockChanges(year)].sort();
  return <><BackLink to="/day-phase">{t('ux.day.card')}</BackLink><PageHead title={t('ux.day.do.date')} sub={t('ux.date.hint')} />
    {plan.error ? <Notice tone="bad">{describeError(plan.error)}</Notice> : plan.data?.available === false ? <Notice tone="warn">{t('dayphase.noSite')}</Notice> : <Grid>
      <Stack>
        <Card>
          <Field label={t('dayphase.unit.date')}>{props => <Input {...props} type="date" value={date} onChange={event => { if (validDate(event.target.value)) choose(event.target.value); }} />}</Field>
          <Hero sub={data && t('ux.date.sun', { rise: clockOf(data.sunrise), set: clockOf(data.sunset) })}>{dayName(date)}</Hero>
          {data ? <><MiniDayBar plan={data} /><DayLegend /></> : <Spinner />}
        </Card>
        <Actions>{days.map(day => <Pill key={day} pressed={day === date} onClick={() => choose(day)}>{dayName(day)}</Pill>)}</Actions>
        <TextLink to="/day-phase/year">{t('ux.date.year')}</TextLink>
      </Stack>
      {data && <PhaseRows plan={data} />}
    </Grid>}</>;
}

export default function DayPhasePage() {
  const path = useLocation().pathname;
  const { loading, own } = useDayContract();
  // Weights, other dates and the year belong to the built-in rule.
  if (!loading && own && /\/(edit|year|date)$/.test(path)) return <><BackLink to="/day-phase">{t('ux.day.card')}</BackLink><PageHead title={t('ux.day.own.other.title')} /><Card><p>{t('ux.day.own.other.text')}</p><Actions><ButtonLink primary to="/day-phase/phases">{t('ux.day.own.other.action')}</ButtonLink></Actions></Card></>;
  if (path.endsWith('/edit')) return <EditTimes />;
  if (path.endsWith('/year')) return <YearPreview />;
  if (path.endsWith('/phases')) return <AllPhases />;
  if (path.endsWith('/people')) return <People />;
  if (path.endsWith('/date')) return <OtherDay />;
  return <TodayPage />;
}
