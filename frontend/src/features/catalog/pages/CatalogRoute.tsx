import { useParams } from 'react-router';
import BulkPage from './BulkPage';
import CatalogHome from './CatalogHome';
import EntryPage from './EntryPage';
import HistoryPage from './HistoryPage';
import ListPage from './ListPage';
import MasterPage from './MasterPage';

/** One lazy chunk for every catalog view under /catalog-care/titles. */
export default function CatalogRoute() {
  const { page } = useParams();
  if (page === 'entry') return <EntryPage />;
  if (page === 'master') return <MasterPage />;
  if (page === 'group') return <BulkPage />;
  if (page === 'lists') return <ListPage kind="lists" />;
  if (page === 'classes') return <ListPage kind="classes" />;
  if (page === 'history') return <HistoryPage />;
  return <CatalogHome />;
}
