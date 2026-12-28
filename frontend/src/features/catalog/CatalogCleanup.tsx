import { useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { t } from '@/i18n';
import { api, ApiError, describeError, type ChangedEntry } from '@/lib/api';
import { refreshRevisionViews } from '@/lib/queries';
import { uuid } from '@/lib/uuid';
import { Button } from '@/components/ui/button';
import { Step } from '@/components/ui/blocks';
import { Collapsible } from '@/components/ui/controls';
import { ConfirmDialog, Dialog } from '@/components/ui/dialog';
import { catalogLabel } from './catalogLabels';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { deepEqual } from '@/lib/json';
import { Field, Input, Select } from '@/components/ui/form';
import { ElapsedTime } from '@/components/ElapsedTime';
import { Notice } from '@/components/ui/layout';
import { titleLabel } from './titleLabel';
import type { Catalog } from './CatalogPage';

interface Row { identity: string; key: string; kind: string; protected: boolean; first_seen: string | null; seen_count: number; source: string }
interface Plan { plan_id: string; plan_digest: string; counts: Record<string, number>; items: Row[]; total: number; filtered: number; selected: string[]; reset_counters: boolean; next_offset: number | null; counters_before: number; catalog_count: number; sources: string[] }
interface Filters { kind: string; since: string; until: string; one: boolean; unmaintained: boolean; source: string }
const initialFilters: Filters = { kind: '', since: '', until: '', one: false, unmaintained: true, source: '' };
export function CatalogCleanup({ catalog, empty = false, label, primary = false }: { catalog: Catalog; empty?: boolean; label?: string; primary?: boolean }) {
  const cache = useQueryClient();
  const [open, setOpen] = useState(false); const [plan, setPlan] = useState<Plan | null>(null);
  const [filters, setFilters] = useState(initialFilters);
  const [selected, setSelected] = useState<string[]>([]); const [reset, setReset] = useState(false);
  const [started, setStarted] = useState(Date.now);
  const [checked, setChecked] = useState(''); const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [result, setResult] = useState('');
  const [requestId, setRequestId] = useState(''); const sequence = useRef(0);
  const [changedEntries, setChangedEntries] = useState<ChangedEntry[]>([]);
  const guard = useEditorGuard(open && !result && (selected.length > 0 || reset || !deepEqual(filters, initialFilters)), () => {
    setOpen(false); setFilters(initialFilters); setSelected([]); setReset(false); setAsking(false); sequence.current++;
  }, busy);
  const key = JSON.stringify([filters, selected, reset]);
  const canApply = !busy && checked === key && !error && (selected.length > 0 || reset);
  const inspect = async (fresh = false, offset = 0, selectFiltered = false) => {
    const seq = ++sequence.current; setStarted(Date.now()); setBusy(true); setError(''); setChangedEntries([]); setAsking(false); setChecked('');
    try {
      const answer = await api<Plan>('catalogs/cleanup/preview', { method: 'POST', interactive: true, body: {
        catalog_id: catalog.catalog_id, definition_version: catalog.version,
        ...(!fresh && plan ? { plan_id: plan.plan_id, selected } : {}),
        filters: { ...filters, since: filters.since ? new Date(filters.since).toISOString() : '', until: filters.until ? new Date(filters.until).toISOString() : '' },
        offset, select_filtered: selectFiltered, reset_counters: reset,
      } });
      if (seq !== sequence.current) return;
      setPlan(answer); setSelected(answer.selected); setChecked(JSON.stringify([filters, answer.selected, answer.reset_counters])); setRequestId(uuid());
    } catch (failure) { if (seq === sequence.current) setError(describeError(failure)); }
    finally { if (seq === sequence.current) setBusy(false); }
  };
  const apply = async () => {
    if (!plan || !canApply) return;
    setAsking(false);
    setStarted(Date.now()); setBusy(true); setError('');
    try {
      const answer = await api<{ removed: number; reset_counters: boolean }>('catalogs/cleanup/apply', { method: 'POST', interactive: true, body: { plan_id: plan.plan_id, plan_digest: plan.plan_digest, request_id: requestId, confirmed: true } });
      setResult(t(answer.reset_counters ? 'b20.cleanup.done' : 'b20.cleanup.removed', { n: answer.removed })); setPlan(null);
      await refreshRevisionViews(cache, 'catalog');
    } catch (failure) { setError(describeError(failure)); setChangedEntries(failure instanceof ApiError ? failure.changedEntries : []); setChecked(''); }
    finally { setBusy(false); }
  };
  // Emptying an area picks every unprotected entry; maintained ones stay.
  const everything = empty && !!plan && selected.length === plan.total - (plan.counts.protected ?? 0);
  const question = everything ? t('ux.care.emptyQ') : !selected.length ? t('ux.care.resetQ') : selected.length === 1 ? t('ux.care.removeOne') : t('ux.care.removeMany', { n: selected.length });
  const names = (plan?.items ?? []).filter(row => selected.includes(row.identity)).slice(0, 3).map(row => titleLabel({ key: row.key }));
  return <>
    <Button variant={primary ? 'primary' : 'secondary'} onClick={() => { setOpen(true); setResult(''); setPlan(null); setSelected([]); void inspect(true, 0, empty); }}>{label ?? t('b20.cleanup.title')}</Button>
    <Dialog open={open} onOpenChange={value => !value && guard.requestClose()} title={empty ? t('ux.care.empty') : t('b20.cleanup.title')} footer={<>
      {!result && <Button disabled={busy} onClick={() => guard.requestClose()}>{t('common.cancel')}</Button>}
      {canApply && plan ? <Button variant="danger" onClick={() => setAsking(true)}>{t('b39.cleanup.apply')}</Button> :
        <Button variant="primary" disabled={busy} onClick={() => result ? guard.requestClose() : void inspect(!plan || !!error)}>{t(result ? 'alpha7.restart.close' : 'b39.preview.check')}</Button>}
    </>}>
      <div className="space-y-4">
        {busy && <div role="status">{t('b39.cleanup.busy')} <ElapsedTime since={started} /></div>}{error && <Notice tone="bad">{error}</Notice>}{result && <Notice tone="info">{result}</Notice>}
        {changedEntries.length > 0 && <Notice tone="warn"><p>{t('b20.cleanup.changed')}</p><ul>{changedEntries.map(row => <li key={row.identity}>{titleLabel(row)}</li>)}</ul></Notice>}
        {plan && <>
          <Step n={1} title={t('b39.cleanup.selection')}>
          <p className="text-sm text-muted">{t('b20.cleanup.explain')}</p>
          <p>{t('b20.cleanup.counts', { total: plan.total, transition: plan.counts.transition ?? 0, unclear: plan.counts.unclear ?? 0, protected: plan.counts.protected ?? 0 })}</p>
          <Collapsible title={t('b20.cleanup.search')}><div className="space-y-3">
          <div className="grid gap-3 md:grid-cols-2">
            <Field label={t('b20.cleanup.kind')}>{p => <Select {...p} value={filters.kind} onChange={e => setFilters({ ...filters, kind: e.target.value })}><option value="">{t('b20.cleanup.all')}</option>{['transition', 'unclear', 'protected'].map(kind => <option key={kind} value={kind}>{t(`b20.cleanup.${kind}`)}</option>)}</Select>}</Field>
            <Field label={t('b20.cleanup.source')}>{p => <Select {...p} value={filters.source} onChange={e => setFilters({ ...filters, source: e.target.value })}><option value="">{t('b20.cleanup.all')}</option>{plan.sources.map((source, index) => <option key={source} value={source}>{source === 'historical' ? t('b20.cleanup.unknownSource') : t('b20.cleanup.sourceNumber', { n: index + 1 })}</option>)}</Select>}</Field>
            <Field label={t('b20.cleanup.since')}>{p => <Input {...p} type="datetime-local" value={filters.since} onChange={e => setFilters({ ...filters, since: e.target.value })} />}</Field>
            <Field label={t('b20.cleanup.until')}>{p => <Input {...p} type="datetime-local" value={filters.until} onChange={e => setFilters({ ...filters, until: e.target.value })} />}</Field>
          </div>
          <label className="block"><input type="checkbox" checked={filters.one} onChange={e => setFilters({ ...filters, one: e.target.checked })} /> {t('b20.cleanup.one')}</label>
          <label className="block"><input type="checkbox" checked={filters.unmaintained} onChange={e => setFilters({ ...filters, unmaintained: e.target.checked })} /> {t('b20.cleanup.unmaintained')}</label>
          </div></Collapsible>
          <div className="ux-actions">
            <Button disabled={busy} onClick={() => void inspect(false, 0, true)}>{t('b20.cleanup.selectFiltered')}</Button>
            <Button disabled={busy} onClick={() => setSelected([])}>{t('b20.cleanup.clear')}</Button>
          </div>
          <p>{t('b20.cleanup.selection', { n: selected.length, filtered: plan.filtered })}</p>
          <ul className="max-h-80 space-y-2 overflow-auto">{plan.items.map(row => <li key={row.identity}><label><input type="checkbox" disabled={busy || row.protected} checked={selected.includes(row.identity)} onChange={e => setSelected(e.target.checked ? [...selected, row.identity] : selected.filter(id => id !== row.identity))} /> {titleLabel({ key: row.key })} · {t(`b20.cleanup.${row.kind}`)} · {t('b20.cleanup.observations', { n: row.seen_count })}</label></li>)}</ul>
          <div className="ux-actions">
            <Button disabled={busy} onClick={() => void inspect(false, 0)}>{t('alpha10.catalog.first')}</Button>
            <Button disabled={busy || plan.next_offset === null} onClick={() => void inspect(false, plan.next_offset ?? 0)}>{t('alpha10.catalog.next')}</Button>
          </div>
          </Step>
          {!busy && checked !== key && <Notice tone="warn">{t('b39.preview.outdated')}</Notice>}
          <Step n={2} title={t('b39.cleanup.effects')}>
          <p>{t('b39.cleanup.impact', { count: selected.length })}</p>
          <label className="block"><input type="checkbox" checked={reset} disabled={busy} onChange={e => setReset(e.target.checked)} /> {t('b20.cleanup.reset', { n: plan.catalog_count, before: plan.counters_before })}</label>
          </Step>
        </>}
      </div>
    </Dialog>
    <ConfirmDialog open={asking && canApply} onOpenChange={setAsking} title={question} tone="danger" onConfirm={() => void apply()}
      confirmLabel={t(!selected.length ? 'ux.care.reset' : selected.length === 1 ? 'ux.care.deleteOne' : 'ux.care.deleteMany')}
      description={<>
        <span className="block font-medium text-fg">{t(selected.length === 1 ? 'ux.care.boxOne' : 'ux.care.box', { area: catalogLabel(catalog), n: selected.length })}</span>
        {names.length > 0 && <span className="block">{names.join(', ')}{selected.length > names.length ? ' …' : ''}</span>}
        {selected.length > 0 && <span className="mt-2 block text-warn">{t(selected.length === 1 ? 'ux.care.goneOne' : 'ux.care.gone')}</span>}
        {reset && <span className="mt-2 block">{t('ux.care.countersReset')}</span>}
      </>} />
    {guard.confirmation}
  </>;
}
