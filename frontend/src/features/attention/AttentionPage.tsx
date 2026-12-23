import { CalendarX, Radio } from 'lucide-react';
import { useSearchParams } from 'react-router';
import { BackLink, PageHead, Row, Rows } from '@/components/ui/blocks';
import { StateCard } from '@/components/StateCard';
import { ButtonLink } from '@/components/ui/blocks';
import { Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { useWaiting } from '@/features/extensions/useWaiting';
import { useNeeds } from './useNeeds';

/** Several possible causes: name and reported reason, the person picks. */
export default function AttentionPage() {
  const [params] = useSearchParams(); const { needs, asked, pending } = useNeeds();
  const only = asked.find(item => item.id === params.get('contract'));
  const waiting = useWaiting();
  const items = only ? needs.filter(item => item.affects.includes(only.name) || item.id.endsWith(`:${only.id}`)) : [...waiting, ...needs];
  const calendars = items.length > 1 && items.every(item => item.source?.calendar);
  const words = t('ux.need.words').split(' '); const count = words[items.length - 2] ?? String(items.length);
  return <>
    <BackLink to={only ? `/contracts/view/${encodeURIComponent(only.id)}` : '/'}>{only ? only.title : t('alpha7.nav.overview')}</BackLink>
    <PageHead title={t(items.every(item => item.source) ? 'ux.need.which' : 'ux.need.list')} sub={items.length > 1 ? t(calendars ? 'ux.need.whichCalendars' : 'ux.need.whichMany', { count }) : undefined} />
    {pending ? <Spinner /> : !items.length ? <StateCard title={t('ux.need.none')} text={t('ux.need.noneText')}><ButtonLink primary to="/">{t('ux.need.toOverview')}</ButtonLink></StateCard>
      : <Rows>{items.map(item => <Row key={item.id} icon={item.source ? item.source.calendar ? CalendarX : Radio : item.icon} title={item.source?.name ?? item.title} sub={item.source?.reason ?? item.text} to={item.action.to} />)}</Rows>}
  </>;
}
