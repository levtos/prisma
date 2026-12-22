import { Card, Grid, PageHead, Rows, Section } from '@/components/ui/blocks';
import { t } from '@/i18n';
import { UserRow } from './blocks';
import { usersOf, type Detail } from './useDetail';

/** Who depends on this answer: directly first, then what hangs on those. */
export function UsersPage({ detail }: { detail: Detail }) {
  const users = usersOf(detail.id, detail.config); const nameOf = (id: string) => detail.answers.find(row => row.id === id)?.name ?? id;
  const ways = [...new Set(users.map(user => user.via))].sort((a, b) => Number(!!a) - Number(!!b));
  return <>
    <PageHead title={t('ux.contract.users')} sub={t('ux.contract.users.sub', { name: detail.asked.name })} />
    {!users.length ? <Card><p>{t('ux.contract.users.none')}</p><p className="ux-small">{t('ux.contract.users.noneSub')}</p></Card>
      : <Grid>{ways.map(way => <Section key={way ?? ''} title={way ? t('ux.contract.users.via', { name: nameOf(way) }) : t('ux.contract.users.direct')}>
        <Rows>{users.filter(user => user.via === way).map(user => <UserRow key={user.id} id={user.id} detail={detail} />)}</Rows>
      </Section>)}</Grid>}
  </>;
}
