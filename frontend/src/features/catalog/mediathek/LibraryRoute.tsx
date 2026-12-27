import { useParams } from 'react-router';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { PageHead } from '@/components/ui/blocks';
import { Notice, Spinner } from '@/components/ui/layout';
import { useManagedCatalogs } from '../pages/data';
import { LibraryWriteProvider } from './LibraryWrite';
import LibraryHome from './LibraryHome';
import TitlePage from './TitlePage';
import { AppsPage, PreferencesPage } from './ScopePages';

export default function LibraryRoute() {
  const catalogs = useManagedCatalogs();
  const { page } = useParams();
  if (catalogs.isPending) return <><PageHead title={t('mediathek.title')} /><Spinner /></>;
  if (catalogs.isError) return <><PageHead title={t('mediathek.title')} />
    <Notice tone="bad">{describeError(catalogs.error)} <Button onClick={() => void catalogs.refetch()}>{t('mediathek.retry')}</Button></Notice></>;
  return <LibraryWriteProvider>
    {page === 'titel' ? <TitlePage catalogs={catalogs.data} />
      : page === 'apps' ? <AppsPage catalogs={catalogs.data} />
      : page === 'vorgaben' ? <PreferencesPage catalogs={catalogs.data} />
      : <LibraryHome catalogs={catalogs.data} />}
  </LibraryWriteProvider>;
}
