import { useSearchParams } from 'react-router';
import { Plus } from 'lucide-react';
import { BackLink, Card, PageHead, Row, Rows, Stack } from '@/components/ui/blocks';
import { Spinner } from '@/components/ui/layout';
import { typeCatalog } from '@/features/authoring/catalog';
import { t } from '@/i18n';
import { useCapabilities, useRevisions } from '@/lib/queries';
import { changeLines, inSentence, stateTime } from './words';

export default function ComparePage() {
  const [params] = useSearchParams();
  const revisions = useRevisions();
  const caps = useCapabilities();
  const [a, b] = ['a', 'b'].map(name => revisions.data?.find(row => row.revision === Number(params.get(name))));
  const back = <BackLink to="/changes/versions">{t('ux.changes.back.versions')}</BackLink>;
  if (revisions.isPending) return <>{back}<PageHead title={t('ux.changes.compare.title')} /><Card><Spinner /></Card></>;
  if (!a || !b) return <>{back}<PageHead title={t('ux.changes.compare.title')} sub={t('ux.changes.compare.gone')} /></>;
  const lines = changeLines(a.config, b.config, typeCatalog(caps.data, b.config));
  const now = Date.now();
  return <>
    {back}
    <PageHead title={t('ux.changes.compare.title')} sub={t('ux.changes.compare.between', { a: stateTime(a.created_at, now), b: inSentence(stateTime(b.created_at, now)) })} />
    <Stack>
      {lines.length ? <Rows>{lines.map(line => <Row key={line.key} icon={line.kind === 'added' ? Plus : undefined} title={line.title} sub={line.sub} to={line.to} />)}</Rows>
        : <Card><p>{t('ux.changes.compare.same')}</p></Card>}
    </Stack>
  </>;
}
