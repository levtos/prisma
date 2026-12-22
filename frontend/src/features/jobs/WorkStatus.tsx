import { Hourglass } from 'lucide-react';
import { Link } from 'react-router';
import { t } from '@/i18n';
import { useOperatingState } from './state';

/** Visible only while jobs run or the published truth is late; all jobs: Änderungen › Aufträge. */
export function WorkStatus() {
  const query = useOperatingState();
  const data = query.isError ? undefined : query.data;
  const count = data?.work?.jobs.filter(job => job.phase === 'waiting' || job.phase === 'running').length ?? 0;
  if (!count && !data?.truth_delayed) return null;
  const label = [data?.truth_delayed && t('work.truthDelayed'), count > 0 && t('ux.shell.jobs', { count })].filter(Boolean).join('. ');
  return <Link to="/jobs" className="ux-icon-button" aria-label={label} title={label}><Hourglass size={18} strokeWidth={1.75} className={data?.truth_delayed ? 'text-warn' : 'text-accent'} aria-hidden="true" /></Link>;
}
