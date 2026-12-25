import { Card, Grid, Hero, PageHead, Row, Rows, Section, TextLink } from '@/components/ui/blocks';
import { Field, Select } from '@/components/ui/form';
import { asArray, asObject, str } from '@/features/authoring/model';
import { isObject } from '@/lib/json';
import { contractHref } from '@/features/authoring/ObjectReadLinks';
import { contractTitle } from '@/features/contracts/presentation';
import { t } from '@/i18n';
import { useNow } from '@/lib/now';
import { clockOf, spanOf } from '@/lib/when';
import { useSearched } from './diagnosis';

const moment = (value: unknown) => typeof value === 'string' && Number.isFinite(Date.parse(value)) ? value : null;

/** How much of a running time is left. Times are stored as points in time, so a restart does not extend them. */
export default function RestartPage() {
  const now = useNow(10_000);
  const { config, contracts, found, envelope, setContract } = useSearched(item => !!item?.state_machine);
  const id = found?.id ?? '';
  const machine = asObject(envelope?.state_machine);
  const running = asObject(machine.deadline);
  const deadline = running.fired === true ? null : moment(running.at);
  const since = moment(machine.since_at);
  // The rules give this state a duration, but no end is stored: the earlier start is missing.
  const definition = asArray(config?.definitions).filter(isObject).find(item => item.type_id === found?.item.type_id && item.type_version === found?.item.type_version);
  const unknown = !deadline && !!asObject(asObject(definition?.machine).deadline_by_state)[str(machine.state)];
  const left = deadline ? Date.parse(deadline) - now : 0;
  return <>
    <PageHead title={t('ux.left.title')} sub={t('ux.left.sub')} />
    <Grid>
      <Card>
        {found ? <Field label={t('ux.diag.contract')}>{props => <Select {...props} value={id} onChange={event => setContract(event.target.value)}>
          {contracts.map(entry => <option key={entry.id} value={entry.id}>{contractTitle(entry.item, entry.id)}</option>)}
        </Select>}</Field> : null}
        <Hero as="h2" className="mt-4">{unknown ? t('ux.left.unknown') : left > 0 ? t('ux.left.still', { time: spanOf(left + 59_999) }) : t('ux.left.none')}</Hero>
        {!unknown && left > 0 && <p className="mt-1">{since
          ? t('ux.left.running', { now: clockOf(now), since: clockOf(since), end: clockOf(deadline!) })
          : t('ux.left.ending', { now: clockOf(now), end: clockOf(deadline!) })}</p>}
        {found && <p className="mt-4"><TextLink to={contractHref(id)}>{t('ux.left.open')}</TextLink></p>}
      </Card>
      {/* Only while it is so: shown all the time, the explanation reads like a fault. */}
      {unknown && <Section title={t('ux.left.missingStart')}>
        <Rows><Row title={t('ux.left.missingWhy')} sub={t('ux.left.missingHelp')} to={`/settings/diagnostics/evidence?${new URLSearchParams({ contract: id })}`} /></Rows>
      </Section>}
    </Grid>
  </>;
}
