import { PageHead, Segments } from '@/components/ui/blocks';
import { t } from '@/i18n';
import { AddSource } from './AddSource';

/** The shared head of the three source tabs. */
export function SourcesHead({ current, add }: { current: 'devices' | 'freshness' | 'catalogs'; add?: 'calendar' }) {
  return <>
    <PageHead title={t('ux.sources.title')} sub={t('ux.sources.sub')} action={<AddSource open={add} />} className="max-sm:[&_.ux-actions]:w-full max-sm:[&_.ux-actions>*]:w-full" />
    <div className="mb-6"><Segments label={t('alpha7.nav.sources')} items={[
      { to: '/sources/devices', label: t('ux.sources.tab.mine'), current: current === 'devices' },
      { to: '/sources/freshness', label: t('ux.sources.tab.freshness'), current: current === 'freshness' },
      { to: '/sources/catalogs', label: t('ux.sources.tab.catalogs'), current: current === 'catalogs' },
    ]} /></div>
  </>;
}
