import { Lock, Radio, TriangleAlert, UsersRound, Wrench } from 'lucide-react';
import type { ReactNode } from 'react';
import { Card, Grid, Hero, Row, Rows, Section, Stack } from '@/components/ui/blocks';
import { t } from '@/i18n';
import { answerText, type Plan } from './server';

export const contractName = (plan: Plan, id: string | null) => (id && plan.names?.[id]) || t('ux.decide.newContract');
export const affectedCount = (count: number) => t(count === 1 ? 'ux.decide.affectedOne' : 'ux.decide.affected', { count });

/** Why the comparison is not complete, one sentence per contract and reason. */
export function gapLines(plan: Plan): string[] {
  return [...new Set(plan.effects.issues.map(issue => t(issue.code === 'reader_missing' ? 'ux.decide.gap.reader' : 'ux.decide.gap.history', { name: contractName(plan, issue.contract) })))];
}
export function protectionLines(plan: Plan): string[] {
  return [...new Set((plan.effects.protection ?? []).map(row => row.code === 'marked'
    ? row.contract ? t('ux.decide.protect.contract', { name: contractName(plan, row.contract) }) : t('ux.decide.protect.tool')
    : row.code === 'shipped' ? t('ux.decide.protect.shipped')
    : t(row.code === 'removal' ? 'ux.decide.protect.removal' : 'ux.decide.protect.range', { name: contractName(plan, row.contract) })))];
}

/**
 * "Folgen": what would change now, what the history says and who depends on it.
 * Three separate blocks, so a page can place its own decision next to them.
 */
export function EffectsView({ plan, children, aside, now }: { plan: Plan; children?: ReactNode; aside?: ReactNode; now?: ReactNode }) {
  const compared = Object.entries(plan.comparison);
  const past = compared.filter(([, change]) => change.history?.compared !== undefined);
  const readers = Object.values(plan.effects.readers ?? {}).reduce((sum, rows) => sum + rows.length, 0);
  const gaps = gapLines(plan); const protection = protectionLines(plan);
  return <Grid>
    <Stack>
      <Card>
        <Hero as="h2" sub={plan.effects.affected.length ? t('ux.decide.affectedHelp') : t('ux.decide.unused')}>{affectedCount(plan.effects.affected.length)}</Hero>
        {plan.verdict === 'green' && <p className="text-ok">{t('ux.decide.passed')}</p>}
        {gaps.map(line => <p key={line} className="text-warn">{line}</p>)}
        {children}
      </Card>
      {protection.length > 0 && <Rows>{protection.map(line => <Row key={line} icon={Lock} title={line} />)}</Rows>}
      {(plan.effects.tools ?? []).length > 0 && <Section title={t('ux.tools.chain.tools')}><Rows>{plan.effects.tools!.map(row => <Row key={row.target} icon={Wrench} title={row.name ?? row.target} tone={row.issue ? 'bad' : 'ok'} sub={t(row.issue ? 'ux.tools.chain.breaks' : 'ux.tools.chain.works')} />)}</Rows></Section>}
      {aside}
    </Stack>
    <Stack>
      <Section title={t('ux.decide.now')}>
        {compared.length ? <Rows>{compared.map(([id, change]) => <Row key={id} icon={Radio} title={contractName(plan, id)}
          sub={<><span className="block">{t('ux.decide.before', { answer: answerText(plan.form, change.before) })}</span><span className="block">{t('ux.decide.after', { answer: answerText(plan.form, change.after) })}</span></>} />)}</Rows>
          : now ?? <Card><p>{t('ux.decide.noNow')}</p></Card>}
      </Section>
      <Section title={t('ux.decide.past')}>
        <Rows>
          {past.map(([id, change]) => <Row key={id} icon={change.history?.complete === false ? TriangleAlert : Radio} title={contractName(plan, id)}
            sub={t('ux.decide.compared', { count: change.history?.compared ?? 0, changed: change.history?.changed ?? 0 })} />)}
          {!past.length && <Row title={t('ux.decide.noPast')} sub={t(compared.some(([, change]) => change.before) ? 'ux.decide.noPastData' : 'ux.decide.noPastNew')} />}
          <Row icon={UsersRound} title={t('ux.decide.readers')} sub={readers ? t(readers === 1 ? 'ux.decide.readersOne' : 'ux.decide.readersMany', { count: readers }) : t('ux.decide.readersNone')} />
        </Rows>
      </Section>
    </Stack>
  </Grid>;
}
