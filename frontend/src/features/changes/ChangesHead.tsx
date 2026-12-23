import { PageHead, Segments } from '@/components/ui/blocks';
import { t } from '@/i18n';

export type ChangesTab = 'drafts' | 'versions' | 'files' | 'jobs';
const TABS: [ChangesTab, string][] = [['drafts', '/changes/drafts'], ['versions', '/changes/versions'], ['files', '/import-export'], ['jobs', '/jobs']];

/** The shared head of the four tabs under „Änderungen“. */
export function ChangesHead({ current }: { current: ChangesTab }) {
  return <>
    <PageHead title={t('ux.changes.title')} sub={t('ux.changes.intro')} />
    <div className="mb-6"><Segments label={t('nav.changes')} items={TABS.map(([tab, to]) => ({ to, label: t(`ux.changes.tab.${tab}`), current: tab === current }))} /></div>
  </>;
}
