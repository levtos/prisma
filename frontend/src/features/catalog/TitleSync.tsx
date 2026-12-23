import { useEffect, useState } from 'react';
import { skipToken, useQuery, useQueryClient } from '@tanstack/react-query';
import { t } from '@/i18n';
import { codeLabel } from '@/i18n/codes';
import { api, ApiError, describeError } from '@/lib/api';
import { uuid } from '@/lib/uuid';
import { refreshRevisionViews, useActiveRevision, useObjectStorage } from '@/lib/queries';
import { Button } from '@/components/ui/button';
import { Field, Input, Select } from '@/components/ui/form';
import { Dialog } from '@/components/ui/dialog';
import { PreviewContracts, PreviewSections } from '@/components/PreviewSections';
import { Notice, PageHeader } from '@/components/ui/layout';
import { ElapsedTime } from '@/components/ElapsedTime';
import { titleKeyParts, titleLabel } from './titleLabel';
import { catalogLabel, catalogValue, contextLabel } from './catalogLabels';

interface Target { catalog_id: string; definition_version: number; scope: string; profile: string }
interface Mapping { mappings: Record<string, Target>; standalone: string[] }
interface Finding { row: number; key?: string; standalone_key?: string; reasons: string[] }
interface Preview {
  plan_id: string; plan_digest: string; at: string; counts: Record<string, number>;
  affected_contracts?: string[];
  can_apply: boolean; mapping: Mapping; mapping_version: number; page: number; page_count: number; page_source_rows: number;
  contexts: { key: string; context: string; source_app: string }[];
  class_warnings?: { catalog_id: string; number: number; count: number }[];
  error_groups: { context: string; reason: string; count: number; details: Finding[] }[];
}
interface Row { catalog_id: string; old_class: string; new_class: string; master?: string; change: string;
  after: { key: string; display_name: string; reviewed_at?: string; hidden_at?: string;
    tc_metadata?: { artist?: string; title?: string; telemetry?: { seen_count: number; first_seen?: string; last_seen?: string } } } }
interface Page extends Preview { items: Row[] }
interface SyncSession {
  runId: string;
  requestId: string;
  expected: number;
  preview: Page | null;
  complete: boolean;
  error: string;
  needsRecheck?: boolean;
  message: string;
  work?: { token: string; startedAt: number };
  cancelToken?: string;
}
export interface SyncCatalog { catalog_id: string; version: number; device_scope?: string | null; display_name?: string }
const date = (value?: string) => value ? new Date(value).toLocaleString('de-DE', { timeZone: 'Europe/Berlin', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) : t('b18.empty');
const sessionKey = ['title-sync-session'] as const;
const idle: SyncSession = { runId: '', requestId: '', expected: 0, preview: null, complete: false, error: '', message: '' };

export function TitleSync({ catalogs, page = false, label }: { catalogs: SyncCatalog[]; page?: boolean; label?: string }) {
  const active = useActiveRevision();
  const rows = useObjectStorage();
  const cache = useQueryClient();
  const { data: session = idle } = useQuery<SyncSession>({ queryKey: sessionKey, queryFn: skipToken, gcTime: Infinity });
  const [open, setOpen] = useState(() => !!cache.getQueryData<SyncSession>(sessionKey)?.runId);
  const [mappingEdit, setMappingEdit] = useState<Mapping | null>(null);
  const [device, setDevice] = useState(''); const [change, setChange] = useState('');
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});
  const { preview, complete, error, message, work } = session;
  const busy = work !== undefined || session.cancelToken !== undefined;
  // Row-backed pages check the affected catalog and mapping in the writer.
  const legacyStandChanged = !rows && session.expected !== active.data?.revision;
  const items = complete ? [] : preview?.items ?? [];
  const mapping = mappingEdit ?? preview?.mapping ?? null;
  const dirty = mappingEdit !== null;
  const loadPage = (id: string) => api<Page>(`title-sync/page?${new URLSearchParams({ plan_id: id })}`);
  const currentWork = (token: string) => cache.getQueryData<SyncSession>(sessionKey)?.work?.token === token;
  const finish = (token: string, patch: Partial<SyncSession>) => {
    cache.setQueryData<SyncSession>(sessionKey, previous =>
      previous?.work?.token === token ? { ...previous, ...patch, work: undefined } : previous);
  };

  const refreshAfterFailure = async (failure: unknown, expected: number) => {
    if (!(failure instanceof ApiError) || failure.status !== 409) return { error: describeError(failure), needsRecheck: false };
    const { data: current } = await active.refetch();
    const error = failure.code === 'active_revision_conflict' && current && current.revision !== expected
      ? t('b39.preview.revisionConflict', { expected, current: current.revision }) : describeError(failure);
    return { error, needsRecheck: true };
  };

  const read = async (edit = false) => {
    const previous = cache.getQueryData<SyncSession>(sessionKey);
    if (previous?.work || previous?.cancelToken || (edit && (!preview || !mapping))) return;
    setOpen(true);
    const id = edit && preview ? preview.plan_id : uuid();
    const expected = active.data?.revision ?? 0;
    const token = uuid();
    cache.setQueryData<SyncSession>(sessionKey, {
      ...session, runId: id, expected, error: '', message: '', needsRecheck: false, work: { token, startedAt: Date.now() },
    });
    try {
      const result = await api<Preview>('title-sync/preview', { method: 'POST', interactive: true, body: {
        expected_active_revision: expected,
        ...(edit && preview && mapping ? { plan_id: id, mapping, expected_mapping_version: preview.mapping_version } : { run_id: id }),
      } });
      if (!currentWork(token)) return;
      cache.setQueryData<SyncSession>(sessionKey, previous =>
        previous?.work?.token === token ? { ...previous, runId: result.plan_id } : previous);
      const page = await loadPage(result.plan_id);
      if (!currentWork(token)) return;
      finish(token, { preview: page, complete: false, requestId: uuid() });
    } catch (failure) {
      finish(token, { ...await refreshAfterFailure(failure, expected), ...(edit ? {} : { preview: null }) });
    }
  };
  useEffect(() => { setMappingEdit(null); setDevice(''); setChange(''); }, [session.requestId]);

  const apply = async () => {
    const previous = cache.getQueryData<SyncSession>(sessionKey);
    if (!preview || dirty || !preview.can_apply || complete || legacyStandChanged || session.needsRecheck
      || previous?.work || previous?.cancelToken) return;
    const token = uuid();
    cache.setQueryData<SyncSession>(sessionKey, {
      ...session, error: '', message: '', work: { token, startedAt: Date.now() },
    });
    try {
      const result = await api<{ changed: number; complete: boolean; page: number }>('title-sync/apply', { method: 'POST', interactive: true, body: {
        plan_id: preview.plan_id, plan_digest: preview.plan_digest, request_id: session.requestId,
      } });
      if (!currentWork(token)) return;
      const progress = t(result.complete ? 'b18.finished' : 'b18.pageSaved', { page: result.page });
      if (result.complete) finish(token, { complete: true, message: progress });
      else {
        const next = await loadPage(preview.plan_id);
        finish(token, { preview: next, message: progress, requestId: uuid() });
      }
      await refreshRevisionViews(cache, 'catalog');
    } catch (failure) {
      finish(token, await refreshAfterFailure(failure, session.expected));
    }
  };
  const abort = async () => {
    const snapshot = cache.getQueryData<SyncSession>(sessionKey) ?? idle;
    setOpen(false);
    if (!snapshot.runId || snapshot.cancelToken) return;
    const token = uuid();
    cache.setQueryData<SyncSession>(sessionKey, { ...snapshot, cancelToken: token });
    try {
      await api('title-sync/cancel', { method: 'POST', body: { plan_id: snapshot.runId } });
      cache.setQueryData<SyncSession>(sessionKey, previous => previous?.cancelToken === token ? idle : previous);
    } catch (failure) {
      if (cache.getQueryData<SyncSession>(sessionKey)?.cancelToken === token) {
        cache.setQueryData<SyncSession>(sessionKey, previous =>
          previous?.cancelToken === token ? { ...previous, cancelToken: undefined, error: describeError(failure) } : previous);
        setOpen(true);
      }
    }
  };
  const update = (key: string, patch: Partial<Target>) => {
    const value = mapping ?? { mappings: {}, standalone: [] };
    setMappingEdit({ ...value, mappings: { ...value.mappings, [key]: { catalog_id: '', definition_version: 1, scope: catalogs.find(c => c.catalog_id === patch.catalog_id)?.device_scope ?? '', profile: 'music', ...value.mappings[key], ...patch } } });
  };
  const locked = busy || complete || (preview?.page ?? 1) > 1;
  const filtered = items.filter(row => (!device || row.catalog_id === device) && (!change || row.change === change));
  const contextName = (key: string) => { const target = mapping?.mappings[key]; const named = catalogs.find(c => c.catalog_id === target?.catalog_id); const row = preview?.contexts.find(row => row.key === key); return named ? catalogLabel(named) : row ? contextLabel(row.key) : t('b15.withoutContext'); };
  const recheck = legacyStandChanged || session.needsRecheck || !preview || complete;
  const trigger = <Button variant="primary" disabled={!session.runId && (!catalogs.length || !active.isSuccess)}
    onClick={() => { if (session.runId) setOpen(true); else void read(); }}>{session.runId && !open ? t('b38.showSync') : label ?? t('b17.sync')}</Button>;
  return <>
    {page ? <PageHeader title={t('b39.nav.titleSync')} description={t('b17.syncDescription')} actions={trigger} /> : trigger}
    <Dialog open={open} onOpenChange={setOpen} title={t('b17.sync')} description={t('b17.syncDescription')} size="xl" footer={<>
      <Button disabled={session.cancelToken !== undefined} onClick={() => void abort()}>{t('b18.abort')}</Button>
      <Button variant="primary" disabled={busy || (!recheck && (dirty || !preview?.can_apply || !items.length))}
        onClick={() => recheck ? void read(dirty && !!preview && !complete) : void apply()}>
        {t(recheck ? (complete ? 'b17.syncAgain' : 'b39.preview.retry') : 'b39.titleSync.save')}
      </Button>
    </>}>
    <div className="space-y-4">
    <div aria-live="polite">
      {busy && <p role="status">{t('b18.busy')}</p>}
      {error && <Notice tone="bad">{error}</Notice>}
      {legacyStandChanged && preview && <Notice tone="warn">{t('b39.preview.outdated')}</Notice>}
      {message && <Notice tone="ok">{message}</Notice>}
    </div>
    {work && <ElapsedTime key={work.token} since={work.startedAt} />}
    {preview && <PreviewSections changes={<>
      <div className="flex flex-wrap gap-5"><dl className="flex flex-wrap gap-5">{['new', 'changed', 'unchanged', 'unmappable'].map(key => <div key={key}><dt>{t(`b17.diff.${key}`)}</dt><dd>{preview.counts[key] ?? 0}</dd></div>)}</dl><p>{t('b18.page', { page: preview.page, total: preview.page_count })}</p></div>
      <p>{t('b17.sourceAt', { at: date(preview.at) })}</p>
      <details open={dirty || !!preview.error_groups.length}><summary>{t('b17.mapping')}</summary><p>{t('b18.mappingHint')}</p>
        {preview.contexts.map(context => { const target = mapping?.mappings[context.key]; return <fieldset key={context.key} className="my-2 grid items-end gap-3 border border-line p-3 lg:grid-cols-4">
          <legend>{contextName(context.key)}</legend>
          <Field label={t('b15.device')}>{p => <Select {...p} disabled={locked} value={target ? `${target.catalog_id}@${target.definition_version}` : ''} onChange={e => { const chosen = catalogs.find(c => `${c.catalog_id}@${c.version}` === e.target.value); update(context.key, { catalog_id: chosen?.catalog_id ?? '', definition_version: chosen?.version ?? 1, scope: chosen?.device_scope ?? '' }); }}>
            <option value="">{t('b4.choose')}</option>{catalogs.map(c => <option key={`${c.catalog_id}@${c.version}`} value={`${c.catalog_id}@${c.version}`}>{catalogLabel(c)}</option>)}</Select>}</Field>
          <Field label={t('b15.profile')}>{p => <Select {...p} disabled={locked} value={target?.profile ?? 'music'} onChange={e => update(context.key, { profile: e.target.value })}>{[['music', 'b15.music'], ['game', 'b15.games'], ['private', 'b15.private']].map(([value, label]) => <option key={value} value={value}>{t(label!)}</option>)}</Select>}</Field>
          <Field label={t('alpha10.catalog.field.scope')}>{p => catalogs.find(c => c.catalog_id === target?.catalog_id)?.device_scope ? <Select {...p} disabled value={target?.scope ?? ''}><option value={target?.scope ?? ''}>{catalogValue('scope', target?.scope ?? '')}</option></Select> : <Input {...p} disabled={locked} value={target?.scope ?? ''} onChange={e => update(context.key, { scope: e.target.value })} />}</Field>
        </fieldset>; })}
        <Button disabled={locked || !dirty} onClick={() => void read(true)}>{t('b17.checkMapping')}</Button>
      </details>
      <div className="flex flex-wrap gap-4">
        <Field label={t('b18.changeFilter')}>{p => <Select {...p} value={change} onChange={e => setChange(e.target.value)}><option value="">{t('alpha10.catalog.all')}</option>{['new', 'changed', 'unchanged'].map(key => <option key={key} value={key}>{t(`b17.diff.${key}`)}</option>)}</Select>}</Field>
        <Field label={t('b18.column.device')}>{p => <Select {...p} value={device} onChange={e => setDevice(e.target.value)}><option value="">{t('b18.allDevices')}</option>{catalogs.map(c => <option key={c.catalog_id} value={c.catalog_id}>{catalogLabel(c)}</option>)}</Select>}</Field>
      </div><p>{t('b18.filterHint')}</p>
      <div className="overflow-x-auto"><table className="w-full table-fixed text-left text-sm" style={{ minWidth: '100rem' }}>
        <thead><tr>{['device', 'artist', 'title', 'class', 'master', 'status', 'sightings', 'first', 'last', 'change'].map(key => <th key={key} scope="col" className="p-2">{t(`b18.column.${key}`)}</th>)}</tr></thead>
        <tbody>{filtered.map((item, index) => { const row = item.after; const meta = row.tc_metadata; const parts = titleKeyParts(row.key); return <tr key={index} className="border-t border-line align-top">
          <td className="break-words p-2">{catalogLabel(catalogs.find(c => c.catalog_id === item.catalog_id) ?? { catalog_id: item.catalog_id, version: 1 })}</td><td className="break-words p-2">{meta?.artist || parts?.artist || t('b18.empty')}</td><td className="break-words p-2">{meta?.title || row.display_name || parts?.title || titleLabel(row) || t('b18.empty')}</td>
          <td className="p-2">{item.old_class || t('b18.empty')} → {item.new_class || t('b18.empty')}</td><td className="break-words p-2">{item.master ? titleLabel({ key: item.master }) : t('b18.empty')}</td><td className="p-2">{row.hidden_at ? t('b17.status.hidden') : row.reviewed_at ? t('b17.status.reviewed') : t('b18.empty')}</td>
          <td className="p-2">{meta?.telemetry ? t('b18.sightings', { n: meta?.telemetry.seen_count }) : t('b18.empty')}</td><td className="p-2">{date(meta?.telemetry?.first_seen)}</td><td className="p-2">{date(meta?.telemetry?.last_seen)}</td><td className="p-2">{t(`b17.diff.${item.change}`)}</td>
        </tr>; })}</tbody>
      </table></div>{!filtered.length && !complete && <p>{t('b18.noRows')}</p>}
    </>} contracts={preview.affected_contracts && <PreviewContracts ids={preview.affected_contracts} config={active.data?.config} />} warnings={<>
      {!!preview.class_warnings?.length && <Notice tone="warn"><ul>{preview.class_warnings.map(row =>
        <li key={`${row.catalog_id}:${row.number}`}>{t('b31.classes.tcFallback', { catalog: row.catalog_id, count: row.count, number: row.number })}</li>
      )}</ul></Notice>}
      {!!preview.error_groups.length && <section aria-label={t('b18.findings')}>{preview.error_groups.map((group, index) => <details key={index} onToggle={event => { const shown = event.currentTarget.open; setExpanded(previous => ({ ...previous, [index]: shown })); }}><summary>{contextName(group.context)} · {codeLabel(group.reason)} · {t('b18.findingCount', { n: group.count })}</summary>
        {expanded[index] && <ul>{group.details.map((finding, i) => <li key={i}>{finding.key ? titleLabel({ key: finding.key }) : t('b18.sourceRow', { n: finding.row })}
          {finding.standalone_key && group.reason === 'title_sync_variant_override' && <Button disabled={locked} onClick={() => { if (mapping) setMappingEdit({ ...mapping, standalone: [...mapping.standalone, finding.standalone_key!] }); }}>{t('b17.standalone')}</Button>}</li>)}</ul>}
      </details>)}</section>}
      <Notice tone="warn">{t('b18.tcWins')}</Notice>
    </>} />}
    </div>
    </Dialog>
  </>;

}
