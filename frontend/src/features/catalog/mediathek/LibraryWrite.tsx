import { createContext, useContext, useRef, useState, type ReactNode } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { t } from '@/i18n';
import { api, ApiError, describeError } from '@/lib/api';
import { useLive } from '@/lib/live-context';
import { keys, refreshRevisionViews, useInfo } from '@/lib/queries';
import { uncertainSave } from '@/lib/save-job';
import { uuid } from '@/lib/uuid';
import type { Registry } from '@/lib/types';
import { PreviewContracts, PreviewSections } from '@/components/PreviewSections';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Notice, Spinner } from '@/components/ui/layout';
import { classLabel } from '../ClassFields';
import { classWord } from '../pages/data';
import { kindLabel, originLabel, type Kind, type LibraryCatalog, type Origin, type RowsRequest, type Values } from './data';

interface TitleState {
  title?: string;
  artist?: string | null;
  app?: string | null;
  season?: number | null;
  episode?: number | null;
  master?: string | null;
  master_title?: string | null;
  reviewed?: boolean;
  deleted?: boolean;
  effective_classification?: string;
  legacy_origin?: Origin;
  effective_class_values?: Values;
  class_origins?: Record<string, Origin>;
  unavailable_class_values?: Values;
  media_kind?: Kind;
  media_kind_origin?: Origin;
}
interface Difference<T> { before: T; after: T }
interface Preview {
  preview_id: string;
  changed_count: number;
  affected_contracts: string[];
  affected_contract_count: number;
  title_diff_count: number;
  title_diffs: Record<string, Difference<TitleState>>;
  defaults: Difference<Values>[];
}
interface Checked { preview: Preview; catalog: LibraryCatalog; onSaved: () => void }

const pendingKey = () => `prisma.mediathek.save:${window.location.pathname}`;
function pendingRequest(): string | null {
  try {
    const value = sessionStorage.getItem(pendingKey());
    return value && /^[a-f0-9-]{36}$/i.test(value) ? value : null;
  } catch { return null; }
}
function remember(id: string | null) {
  try {
    if (id) sessionStorage.setItem(pendingKey(), id);
    else sessionStorage.removeItem(pendingKey());
  } catch { /* The current session can still inspect the known request. */ }
}

interface Writer {
  locked: string | null;
  busy: boolean;
  check: (catalog: LibraryCatalog, body: RowsRequest, onSaved: () => void, onError?: (error: unknown) => void) => Promise<void>;
}
const Context = createContext<Writer | null>(null);
export function useLibraryWrite() {
  const writer = useContext(Context);
  if (!writer) throw new Error(t('mediathek.editorUnavailable'));
  return writer;
}

export function LibraryWriteProvider({ children }: { children: ReactNode }) {
  const info = useInfo();
  const live = useLive();
  const cache = useQueryClient();
  const [checked, setChecked] = useState<Checked | null>(null);
  const [busy, setBusy] = useState(false);
  const active = useRef(false);
  const previewTrigger = useRef<HTMLElement | null>(null);
  const [pending, setPending] = useState(pendingRequest);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const lock = info.data?.object_storage !== true ? t('mediathek.storageLock')
    : live.service?.load?.state === 'geschützt' ? t('mediathek.protectionLock')
    : ['offline', 'mismatch', 'reconnecting'].includes(live.connection) ? t('mediathek.connectionLock')
    : null;
  const config = useQuery({
    queryKey: keys.export,
    enabled: !!checked?.preview.affected_contracts.length,
    queryFn: ({ signal }) => api<Registry>('registry/active/export', { signal }),
  });
  const start = () => { active.current = true; setBusy(true); setError(''); setSaved(false); };
  const end = () => { active.current = false; setBusy(false); };
  const done = async () => {
    remember(null);
    setPending(null);
    setChecked(null);
    checked?.onSaved();
    await refreshRevisionViews(cache, 'catalog');
    setSaved(true);
  };
  const check: Writer['check'] = async (catalog, body, onSaved, onError) => {
    if (active.current || pending || lock || catalog.lifecycle === 'retired') return;
    previewTrigger.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    start();
    setChecked(null);
    try {
      const preview = await api<Preview>('catalogs/rows/preview', { method: 'POST', body, interactive: true });
      setChecked({ preview, catalog, onSaved });
    } catch (failure) {
      if (onError) onError(failure);
      else setError(describeError(failure));
    } finally { end(); }
  };
  const save = async () => {
    if (!checked?.preview.changed_count || active.current || pending || lock) return;
    start();
    const id = uuid();
    remember(id);
    try {
      await api('catalogs/rows/save', { method: 'POST', body: { preview_id: checked.preview.preview_id, request_id: id }, interactive: true });
      await done();
    } catch (failure) {
      if (uncertainSave(failure) && !(failure instanceof ApiError && failure.beforeExecution)) {
        setPending(id);
      } else {
        remember(null);
        setError(describeError(failure));
        setChecked(null);
        if (failure instanceof ApiError && failure.kind === 'conflict') await refreshRevisionViews(cache, 'catalog');
      }
    } finally { end(); }
  };
  const recover = async () => {
    if (!pending || active.current) return;
    start();
    try {
      const outcome = await api<{ status: 'completed' | 'not_found' }>(`registry/activation-requests/catalog-rows:${pending}`);
      if (outcome.status === 'completed') await done();
      else setError(t('mediathek.noReceipt'));
    } catch (failure) { setError(describeError(failure)); }
    finally { end(); }
  };
  const deleting = Object.values(checked?.preview.title_diffs ?? {}).filter(diff => diff.after.deleted && !diff.before.deleted).length;
  const close = () => {
    if (active.current) return;
    setChecked(null);
    setError('');
    const trigger = previewTrigger.current;
    requestAnimationFrame(() => { if (trigger?.isConnected) trigger.focus(); });
  };
  return <Context.Provider value={{ locked: pending ? t('mediathek.uncertain') : lock, busy, check }}>
    {pending && <Notice tone="warn" className="mb-4" title={t('mediathek.uncertain')}>
      <Button disabled={busy} onClick={() => void recover()}>{t('mediathek.checkReceipt')}</Button>
    </Notice>}
    {error && <Notice tone="bad" className="mb-4">{error}</Notice>}
    {saved && <Notice tone="ok" className="mb-4">{t('mediathek.saved')}</Notice>}
    {children}
    {checked && !pending && <Dialog open size="lg" title={t('mediathek.preview')} onOpenChange={shown => { if (!shown) close(); }}
      description={t('mediathek.afterSave')} footer={<>
        <Button autoFocus disabled={busy} onClick={close}>{t('mediathek.back')}</Button>
        {!!checked.preview.changed_count && <Button variant="primary" disabled={busy || !!lock} onClick={() => void save()}>{t(deleting ? 'mediathek.delete' : 'mediathek.save')}</Button>}
      </>}>
      {busy && <Spinner label={t('mediathek.saving')} />}
      {lock && <Notice tone="warn">{lock}</Notice>}
      {!!deleting && <Notice tone="warn">{t('mediathek.deleting', { count: deleting })}</Notice>}
      {checked.preview.changed_count ? <PreviewSections
        changes={<Differences preview={checked.preview} catalog={checked.catalog} />}
        contracts={<PreviewContracts ids={config.data ? checked.preview.affected_contracts : []} config={config.data} count={checked.preview.affected_contract_count} />}
      /> : <p>{t('mediathek.unchanged')}</p>}
    </Dialog>}
  </Context.Provider>;
}

interface FieldDiff { label: string; before: string; after: string }
const dash = (value?: string | null) => value || '–';
const withOrigin = (value: string, origin?: Origin) => origin ? `${value} · ${originLabel(origin)}` : value;
const yesNo = (value?: boolean) => t(value ? 'mediathek.reviewed' : 'mediathek.openMark');
const groupName = (side: TitleState) => side.master ? side.master_title || t('mediathek.parent') : t('mediathek.independent');

function titleDifferences({ before, after }: Difference<TitleState>, catalog: LibraryCatalog): FieldDiff[] {
  const fields: FieldDiff[] = [];
  if (!before.deleted !== !after.deleted) fields.push({
    label: t('mediathek.title'), before: t(before.deleted ? 'mediathek.deletedView' : 'mediathek.present'),
    after: t(after.deleted ? 'mediathek.deletedView' : 'mediathek.present'),
  });
  if (before.title !== after.title) fields.push({ label: t('mediathek.titleField'), before: dash(before.title), after: dash(after.title) });
  if (before.artist !== after.artist) fields.push({ label: t('mediathek.artist'), before: dash(before.artist), after: dash(after.artist) });
  if (before.app !== after.app) fields.push({ label: t('mediathek.app'), before: dash(before.app), after: dash(after.app) });
  for (const key of ['season', 'episode'] as const) if (before[key] !== after[key]) fields.push({
    label: t(`mediathek.${key}`), before: String(before[key] ?? '–'), after: String(after[key] ?? '–'),
  });
  if (before.master !== after.master) fields.push({ label: t('mediathek.parent'), before: groupName(before), after: groupName(after) });
  if (before.reviewed !== after.reviewed) fields.push({ label: t('mediathek.review'), before: yesNo(before.reviewed), after: yesNo(after.reviewed) });
  if (before.media_kind !== after.media_kind || before.media_kind_origin !== after.media_kind_origin) fields.push({
    label: t('mediathek.mediaKind'),
    before: withOrigin(kindLabel(before.media_kind), before.media_kind_origin),
    after: withOrigin(kindLabel(after.media_kind), after.media_kind_origin),
  });
  if (before.effective_classification !== after.effective_classification || before.legacy_origin !== after.legacy_origin) fields.push({
    label: t('mediathek.content'),
    before: withOrigin(classWord(catalog, before.effective_classification), before.legacy_origin),
    after: withOrigin(classWord(catalog, after.effective_classification), after.legacy_origin),
  });
  for (const definition of catalog.class_definitions ?? []) {
    const key = definition.class_key;
    const label = key === 'light_look' ? t('mediathek.lightLook') : definition.display_name;
    const oldValue = before.effective_class_values?.[key], newValue = after.effective_class_values?.[key];
    const oldOrigin = before.class_origins?.[key], newOrigin = after.class_origins?.[key];
    if (oldValue !== newValue || oldOrigin !== newOrigin) fields.push({
      label, before: withOrigin(classLabel(definition, oldValue), oldOrigin), after: withOrigin(classLabel(definition, newValue), newOrigin),
    });
    const oldMissing = before.unavailable_class_values?.[key], newMissing = after.unavailable_class_values?.[key];
    if (oldMissing !== newMissing) fields.push({
      label: t('mediathek.unavailableValue', { name: label }), before: classLabel(definition, oldMissing), after: classLabel(definition, newMissing),
    });
  }
  return fields;
}

function DiffLines({ fields }: { fields: FieldDiff[] }) {
  return <dl className="mt-1 grid gap-y-1 text-sm">
    {fields.map(item => <div key={item.label} className="grid gap-x-3 break-words sm:grid-cols-[minmax(8rem,1fr)_2fr]">
      <dt className="text-muted">{item.label}</dt><dd>{item.before} → {item.after}</dd>
    </div>)}
  </dl>;
}
function Differences({ preview, catalog }: { preview: Preview; catalog: LibraryCatalog }) {
  const entries = Object.entries(preview.title_diffs);
  return <div className="space-y-3 break-words">
    {preview.defaults.map(({ before, after }, index) => <div key={index} className="rounded border border-line p-3">
      <strong>{t('mediathek.preferences')}</strong>
      <DiffLines fields={(catalog.class_definitions ?? []).filter(({ class_key }) => before[class_key] !== after[class_key]).map(definition => ({
        label: definition.class_key === 'light_look' ? t('mediathek.lightLook') : definition.display_name,
        before: classLabel(definition, before[definition.class_key]),
        after: classLabel(definition, after[definition.class_key]),
      }))} />
    </div>)}
    {preview.title_diff_count > 0 && <p>{t('mediathek.affected', { count: preview.title_diff_count })}</p>}
    {entries.map(([key, diff]) => <div key={key} className="rounded border border-line p-3">
      <strong>{diff.after.title || diff.before.title || t('mediathek.titleField')}</strong>
      <DiffLines fields={titleDifferences(diff, catalog)} />
    </div>)}
    {preview.title_diff_count > entries.length && <p>{t('b38.objects.more', { count: preview.title_diff_count - entries.length })}</p>}
  </div>;
}
