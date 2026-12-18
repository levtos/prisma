import { useLive } from '@/lib/live-context';
import { Notice } from '@/components/ui/layout';
import { t } from '@/i18n';

export function SleepUpgrade() {
  const status = useLive().service?.sleep_upgrade;
  return <UpgradeNotice status={status} />;
}

export function UpgradeNotice({status}: {status?: string | undefined}) {
  return status ? <Notice tone="warn">{t(status === 'waiting' ? 'somnus.waiting' : 'somnus.review')}</Notice> : null;
}
