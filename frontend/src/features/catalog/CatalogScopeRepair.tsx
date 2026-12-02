import { useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { t } from '@/i18n';
import { api, ApiError, describeError } from '@/lib/api';
import { refreshRevisionViews, useActiveRevision } from '@/lib/queries';
import { uuid } from '@/lib/uuid';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { EffectStrip } from '@/features/authoring/DraftEditor';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { PreviewContracts, PreviewSections } from '@/components/PreviewSections';
import { ElapsedTime } from '@/components/ElapsedTime';
import { Notice } from '@/components/ui/layout';
import { catalogLabel } from './catalogLabels';
import { titleLabel } from './titleLabel';

interface Finding { identity: string; key: string; display_name: string; reason: string; master_before: string | null; master_after: string | null }
interface Plan { affected_contracts?: string[]; complete: boolean; plan_digest: string; clear_pc: boolean; catalogs: { catalog_id: string; definition_version: number; moved: number; collisions: number; removed: number; conflicts?: number; findings?: Finding[] }[] }

export function CatalogScopeRepair({ activeRevision }: { activeRevision: number }) {
  const cache = useQueryClient();
  const active = useActiveRevision();
  const [open, setOpen] = useState(false); const [clearPc, setClearPc] = useState(true);
  const [plan, setPlan] = useState<Plan | null>(null); const [busy, setBusy] = useState(false); const [error, setError] = useState('');
  const guard = useEditorGuard(open && !clearPc && !plan?.complete, () => { setOpen(false); setClearPc(true); ++sequence.current; }, busy);
  const [started, setStarted] = useState(Date.now);
  const requestId = useRef(uuid()); const sequence = useRef(0); const checkedRevision = useRef(0);
  const refreshAfterConflict = (failure: unknown) => {
    if (failure instanceof ApiError && failure.status === 409) void refreshRevisionViews(cache, 'catalog');
  };
  const inspect = async (clear = clearPc) => {
    const serial = ++sequence.current; setStarted(Date.now()); setBusy(true); setError(''); setPlan(null); checkedRevision.current = activeRevision;
    try { const result = await api<Plan>('catalogs/scope/preview', { method: 'POST', interactive: true, body: { clear_pc: clear, expected_active_revision: activeRevision } }); if (serial === sequence.current) { setPlan(result); requestId.current = uuid(); } }
    catch (failure) { if (serial === sequence.current) { setError(describeError(failure)); refreshAfterConflict(failure); } }
    finally { if (serial === sequence.current) setBusy(false); }
  };
  const apply = async () => {
    if (!plan || plan.complete || busy || checkedRevision.current !== activeRevision) return;
    setStarted(Date.now()); setBusy(true); setError('');
    try {
      setPlan(await api<Plan>('catalogs/scope/apply', { method: 'POST', interactive: true, body: { expected_active_revision: activeRevision, clear_pc: clearPc, plan_digest: plan.plan_digest, request_id: requestId.current, confirmed: true } }));
      await refreshRevisionViews(cache, 'catalog');
    } catch (failure) { setError(describeError(failure)); setPlan(null); refreshAfterConflict(failure); }
    finally { setBusy(false); }
  };
  const fresh = !!plan && !plan.complete && checkedRevision.current === activeRevision && !error;
  const counts = (plan?.catalogs ?? []).reduce((sum, row) => ({
    moved: sum.moved + row.moved,
    removed: sum.removed + row.removed,
    conflicts: sum.conflicts + (row.conflicts ?? row.collisions),
  }), { moved: 0, removed: 0, conflicts: 0 });
  return <>
    <Button disabled={!activeRevision} onClick={() => { setOpen(true); void inspect(); }}>{t('b21.repair.title')}</Button>
    <Dialog open={open} onOpenChange={value => !value && guard.requestClose()} title={t('b21.repair.title')} footer={<>
      {!plan?.complete && <Button disabled={busy} onClick={() => guard.requestClose()}>{t('common.cancel')}</Button>}
      <Button variant={fresh ? 'danger' : 'primary'} disabled={busy || !activeRevision} onClick={() => fresh ? void apply() : plan?.complete ? guard.requestClose() : void inspect()}>{t(plan?.complete ? 'alpha7.restart.close' : fresh ? 'b39.preview.save' : 'b39.preview.retry')}</Button>
    </>}>
      <EffectStrip effect="catalog" />
      <div className="space-y-4">

        <label><input type="checkbox" checked={clearPc} disabled={busy || plan?.complete} onChange={event => { setClearPc(event.target.checked); void inspect(event.target.checked); }} /> {t('b21.repair.pc')}</label>
        {busy && <div role="status">{t('b39.scope.busy')} <ElapsedTime since={started} /></div>}{error && <Notice tone="bad">{error}</Notice>}
        {!!plan && !plan.complete && !fresh && <Notice tone="warn">{t('b39.preview.outdated')}</Notice>}
        {plan?.complete ? <Notice tone="info">{t('b21.repair.done')}</Notice> : plan && <PreviewSections changes={<>
          <p>{t('b39.scope.counts', counts)}</p>
          <ul>{plan.catalogs.map(row => <li key={row.catalog_id}>
          <p>{catalogLabel({ catalog_id: row.catalog_id, version: row.definition_version })}: {t('b21.repair.counts', { moved: row.moved, collisions: row.collisions, removed: row.removed })}</p>
          {!!row.conflicts && <details><summary>{t('b21.repair.resolutions', { n: row.conflicts })}</summary><ul>{row.findings?.map((finding, index) => <li key={`${finding.identity}-${index}`} className="my-3">
            <p>{titleLabel(finding)}</p><p>{t(`b21.repair.resolution.${finding.reason}`)}</p>
            <p>{t('b21.repair.masterBefore')}: {finding.master_before ? titleLabel({ key: finding.master_before }) : t('alpha10.catalog.independent')}</p>
            <p>{t('b21.repair.masterAfter')}: {finding.master_after ? titleLabel({ key: finding.master_after }) : t('alpha10.catalog.independent')}</p>
          </li>)}</ul></details>}
        </li>)}</ul></>} contracts={plan.affected_contracts && <PreviewContracts ids={plan.affected_contracts} config={active.data?.config} />} warnings={<Notice tone="warn">{t('b21.repair.explain')}</Notice>} />}
      </div>
    </Dialog>
    {guard.confirmation}
  </>;
}
