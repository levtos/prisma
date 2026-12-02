import { TriangleAlert } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { t } from '@/i18n';
import { asArray, str } from '@/features/authoring/model';
import { isObject } from '@/lib/json';
import type { Registry } from '@/lib/types';

export function PreviewContracts({ ids, config, count = ids.length }: { ids: string[]; config?: Registry | null; count?: number }) {
  const names = new Map(asArray(config?.contracts).filter(isObject).map(row => [str(row.contract_id), str(row.display_name)]));
  const shown = ids.slice(0, 10);
  return <>
    <p>{t('b39.catalog.contractCount', { count })}</p>
    {shown.length > 0 && <ul className="list-disc break-words pl-5">{shown.map(id => <li key={id}><Link className="underline" to={`/contracts/view/${encodeURIComponent(id)}`}>{names.get(id) || id}</Link></li>)}</ul>}
    {shown.length > 0 && count > shown.length && <p className="text-muted">{t('b38.objects.more', { count: count - shown.length })}</p>}
  </>;
}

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
