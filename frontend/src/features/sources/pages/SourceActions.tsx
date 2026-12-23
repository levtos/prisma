import { useNavigate, useParams } from 'react-router';
import { BackLink, PageHead } from '@/components/ui/blocks';
import { Spinner } from '@/components/ui/layout';
import { ReadOnlyNotice } from '@/features/authoring/DraftBar';
import { sourceHref } from '@/features/authoring/ObjectReadLinks';
import { t } from '@/i18n';
import { ManualSourcePanel } from '../ManualSourcePanel';
import { SourceMigrationDialog } from '../SourceMigrationDialog';
import { useSources } from './useSources';

function useSource() {
  const { sourceId = '' } = useParams();
  const { items, loading } = useSources();
  return { sourceId, loading, item: items.find(entry => entry.id === sourceId) };
}

/** "Andere Art verwenden" as a page of its own; nothing changes before the check. */
export function MovePage() {
  const { sourceId, loading, item } = useSource();
  const navigate = useNavigate();
  return <>
    <BackLink to={sourceHref(sourceId)}>{item?.name ?? t('ux.sources.tab.mine')}</BackLink>
    <PageHead title={t('ux.sources.otherKind')} sub={t('ux.sources.otherKind.lead')} />
    {loading ? <Spinner /> : <SourceMigrationDialog key={sourceId} sourceId={sourceId} page onClose={() => void navigate(sourceHref(sourceId))} />}
  </>;
}

/** "Von Hand eintragen" for one own value. */
export default function ManualPage() {
  const { sourceId, loading, item } = useSource();
  return <>
    <BackLink to="/sources/devices">{t('ux.sources.tab.mine')}</BackLink>
    <PageHead title={t('ux.manual.title')} sub={t('ux.manual.sub')} />
    <ReadOnlyNotice what={t('features.sources.SourcesPage.sources_bindings_613cff')} />
    {loading ? <Spinner /> : item?.manual ? <ManualSourcePanel sourceId={sourceId} heading={false} /> : <PageHead title={t('ux.sources.gone')} sub={t('ux.sources.gone.text')} />}
  </>;
}
