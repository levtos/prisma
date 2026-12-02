import { TriangleAlert } from 'lucide-react';
import type { ReactNode } from 'react';
import { t } from '@/i18n';

export function PreviewSections({ changes, contracts, warnings }: {
  changes?: ReactNode;
  contracts?: ReactNode;
  warnings?: ReactNode;
}) {
  return <div className="space-y-4">
    {changes != null && <section className="space-y-2"><h3 className="font-semibold">{t('b39.preview.changes')}</h3>{changes}</section>}
    {contracts != null && <section className="space-y-2"><h3 className="font-semibold">{t('b39.preview.contracts')}</h3>{contracts}</section>}
    {warnings != null && <section className="space-y-2">
      <h3 className="flex items-center gap-2 font-semibold"><TriangleAlert size={16} aria-hidden="true" />{t('b39.preview.warnings')}</h3>
      {warnings}
    </section>}
  </div>;
}
