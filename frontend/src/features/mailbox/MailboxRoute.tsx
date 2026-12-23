import { useParams } from 'react-router';
import CalendarSourcePage from './CalendarSourcePage';
import DayPage from './DayPage';
import MailboxHome from './MailboxHome';
import StatusPage from './StatusPage';
import WordsPage, { AssignPage } from './WordsPage';

/** One lazy chunk for every view under /mailbox/calendar. */
export default function MailboxRoute() {
  const { page, kind } = useParams();
  if (kind) return <WordsPage />;
  if (page === 'source') return <CalendarSourcePage />;
  if (page === 'day') return <DayPage />;
  if (page === 'status') return <StatusPage />;
  if (page === 'assign') return <AssignPage />;
  return <MailboxHome />;
}
