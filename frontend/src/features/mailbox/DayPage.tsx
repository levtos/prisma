import { useSearchParams } from 'react-router';
import { BackLink, Card, Grid, Hero, PageHead, Row, Rows, Section } from '@/components/ui/blocks';
import { Field, Input } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { asArray } from '@/features/authoring/model';
import { contractHref } from '@/features/authoring/ObjectReadLinks';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { isObject } from '@/lib/json';
import { tomorrow, useCalendars, useDay } from './calendar';
import { HOME } from './MailboxHome';

/** "Tag wählen": every matching rule, the first one counts. Titles of appointments are never shown. */
export default function DayPage() {
  const [params, setParams] = useSearchParams();
  const date = params.get('date') ?? tomorrow();
  const day = useDay(date);
  const { config, calendars } = useCalendars();
  const wake = asArray(config?.contracts).filter(isObject).find(row => row.type_id === 'wake.plan_view' && row.enabled !== false);
  const kinds = day.data?.status === 'known' ? day.data.kinds : [];
  const missing = calendars.find(calendar => calendar.id === day.data?.source_id);
  return <>
    <BackLink to={HOME}>{t('ux.mailbox.back')}</BackLink>
    <PageHead title={t('ux.mailbox.pick')} sub={t('ux.mailbox.day.sub')} />
    <Grid>
      <Card className="space-y-3">
        <Field label={t('ux.mailbox.day')}>{props => <Input {...props} type="date" value={date} onChange={event => setParams({ date: event.target.value }, { replace: true })} />}</Field>
        {day.isError ? <Notice tone="bad">{describeError(day.error)}</Notice> : !day.data ? <Spinner />
          : <Hero as="h2" sub={<p>{t(kinds.length ? `ux.mailbox.means.${kinds[0]}` : day.data.status === 'unavailable' ? 'ux.mailbox.noRule' : 'ux.mailbox.day.missing')}</p>}>
            {kinds.length ? t(`ux.mailbox.kind.${kinds[0]}`) : t('ux.mailbox.unknown')}
          </Hero>}
      </Card>
      <Section title={t('ux.mailbox.why')}><Rows>
        {kinds.map((kind, index) => <Row key={kind} title={t(`ux.mailbox.kind.${kind}`)} sub={t(index === 0 ? 'ux.mailbox.why.first' : 'ux.mailbox.why.also')} />)}
        {missing && <Row title={missing.name} sub={t('ux.mailbox.why.missing')} to={`${HOME}/source?id=${encodeURIComponent(missing.id)}`} />}
        {!kinds.length && !missing && <div className="ux-row"><span className="ux-row-main">{t('ux.mailbox.why.none')}</span></div>}
        {wake && <Row title={t('ux.mailbox.byHand')} sub={t('ux.mailbox.byHand.sub')} to={contractHref(String(wake.contract_id))} />}
      </Rows></Section>
    </Grid>
  </>;
}
