import { Link } from 'react-router';
import { Collapsible } from '@/components/ui/controls';
import { Hero } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Notice } from '@/components/ui/layout';
import { changedPaths } from '@/features/authoring/locate';
import { t } from '@/i18n';
import type { JsonObject } from '@/lib/json';
import { differences, losesAllContracts } from './differences';

/** Comparison of two whole states: plain language first, the technical paths only on request. */
export function Comparison({ before, after, onOther }: { before: JsonObject; after: JsonObject; onOther?: () => void }) {
  const paths = changedPaths(before, after);
  if (paths.length === 0) return <div className="space-y-4"><Hero sub={t('ux.diff.equal.sub')}>{t('diff.same')}</Hero>{onOther && <Button onClick={onOther}>{t('ux.diff.equal.other')}</Button>}</div>;
  const rows = differences(before, after);
  return <div className="space-y-3">
    {losesAllContracts(before, after) && <Notice tone="warn">{t('diff.empty')}</Notice>}
    <p className="text-sm text-muted">{t('diff.summary', { count: rows.length || paths.length })}</p>
    <ul className="max-h-[55vh] list-none space-y-2 overflow-auto p-0 text-sm">
      {rows.map(row => <li key={`${row.collection}:${row.id}`} className="rounded-[var(--radius)] border border-line px-3 py-2">
        <p className="font-medium">{t(`diff.${row.change}`, { kind: t(`diff.kind.${row.collection}`), name: row.name })}</p>
        {row.name_change && <p className="text-muted">{t('diff.name', { old: row.name_change.before, new: row.name_change.after })}</p>}
        {row.enabled_change && <p className="text-muted">{t('diff.state', { old: t(row.enabled_change.before ? 'diff.on' : 'diff.off'), new: t(row.enabled_change.after ? 'diff.on' : 'diff.off') })}</p>}
        {row.more > 0 && <p className="text-muted">{t('diff.more', { count: row.more })}</p>}
        {row.collection === 'contracts' && row.change !== 'removed' && <Link className="inline-flex min-h-11 items-center text-accent underline underline-offset-2" to={`/contracts/view/${encodeURIComponent(row.id)}`}>{t('diff.open')}</Link>}
      </li>)}
    </ul>
    <Collapsible title={t('diff.technical')}><ul className="mono max-h-[30vh] overflow-auto text-xs">{paths.map(path => <li key={path} className="border-b border-line/60 py-1">{path}</li>)}</ul></Collapsible>
  </div>;
}
