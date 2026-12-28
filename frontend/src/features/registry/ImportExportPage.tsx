import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { useQueryClient } from '@tanstack/react-query';
import { hasTranslation, t } from '@/i18n';
import { Actions, BackLink, ButtonLink, Card, PageHead, Stack, TextButton } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, FileInput, Input, Select } from '@/components/ui/form';
import { Notice } from '@/components/ui/layout';
import { useWorkingDocument } from '@/features/authoring/WorkingDocument';
import { api, describeError } from '@/lib/api';
import { uuid } from '@/lib/uuid';
import { useActiveExport, useActiveRevision, useCapabilities, useInfo } from '@/lib/queries';
import { BatchSaveDialog, type BatchEdit } from '@/features/authoring/BatchSaveDialog';
import { typeCatalog } from '@/features/authoring/catalog';
import { ElapsedTime } from '@/components/ElapsedTime';
import type { Draft } from '@/lib/types';
import type { Registry } from '@/lib/types';
import { FreshnessAssignment, type FreshnessChoices } from '@/features/sources/FreshnessAssignment';
import { asArray } from '@/features/authoring/model';
import { isObject, type Json } from '@/lib/json';
import { currentDraft } from './authoring';
import { importFreshnessSources } from '@/features/sources/freshness';
import { TitleImport } from './TitleImport';
import { objectDifference } from '@/features/changes/words';
import { useEditorial } from '@/features/editorial/Editorial';
import { categoryKeys, type Category, type ObjectRef } from '@/features/editorial/model';
import { contractTitle } from '@/features/contracts/presentation';

interface Preview { catalog_migrations?: { catalog_id: string; entries: number; before: Record<string, number>; after: Record<string, number> }[]; configuration_issues?: { message: string }[]; can_correct_origins?: boolean; config: Registry; display_name_changes?: { id: string; before: string; after: string }[]; freshness_changed_sources?: string[]; catalog_entries?: number; editorial_entries?: number; preview_id?: string; plan_digest: string; added: number; reused: number; removed?: string[]; conflicts: string[]; unresolved: string[]; editorial_versions: Record<string, number>; editorial_changed: Record<string, boolean>; package: { config: Registry; editorial: { object: { kind: string; id: string }; category: string; room: { name: string } }[] } }
type Resolution = 'keep' | 'file' | { new_id: string };

const categoryName = (value: string) => value in categoryKeys ? t(`alpha9.category.${categoryKeys[value as Category]}`) : value;
const placeText = (row: { category: string; room: { name: string } }) =>
  t('ux.changes.read.place', { room: row.room.name || t('ux.changes.read.noRoom'), group: categoryName(row.category) });
const kindName = (key: string) => {
  const name = `ux.changes.read.kind.${key.slice(0, key.indexOf(':'))}`;
  return t(hasTranslation(name) ? name : 'ux.changes.read.kind.other');
};

/** Reading a file: look at what differs, decide per thing, and only then keep it. */
export default function ImportExportPage() {
  const active = useActiveRevision(); const exported = useActiveExport(); const doc = useWorkingDocument(); const cache = useQueryClient(); const navigate = useNavigate();
  const rows = useInfo().data?.object_storage === true;
  const caps = useCapabilities(); const editorial = useEditorial();
  const [batch, setBatch] = useState<{ edit: BatchEdit; revision: number } | null>(null);
  const [started, setStarted] = useState(Date.now);
  const [fileText, setFileText] = useState(''); const [filename, setFilename] = useState('');
  const [preview, setPreview] = useState<Preview | null>(null); const [resolutions, setResolutions] = useState<Record<string, Resolution>>({});
  const [editorialChoices, setEditorialChoices] = useState<Record<string, string>>({}); const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [intoDraft, setIntoDraft] = useState(false);
  const [onlyAdd, setOnlyAdd] = useState(false);
  // Which preview the removal was confirmed for; another preview asks again.
  const [confirmed, setConfirmed] = useState('');
  const [requestId, setRequestId] = useState(''); const [stale, setStale] = useState(false);
  const [freshnessChoices, setFreshnessChoices] = useState<FreshnessChoices>({});
  const [checking, setChecking] = useState(false);
  const [checkedKey, setCheckedKey] = useState('');
  const [removeUnsupportedOrigins, setRemoveUnsupportedOrigins] = useState(false);
  const requestSequence = useRef(0);
  const isContract = (() => { try { return JSON.parse(fileText).scope === 'contract'; } catch { return false; } })();
  const draftTarget = isContract && (!rows || intoDraft);
  const targetUnavailable = draftTarget && (!doc.draft || !currentDraft(doc.draft, active.data?.revision ?? 0) || doc.dirty);
  const adds = onlyAdd && !isContract;
  const body = () => ({ package_text: fileText, resolutions, editorial_choices: editorialChoices, freshness_choices: freshnessChoices, ...(adds ? { only_add: true } : {}), ...(rows && !draftTarget ? { apply_to_active: true } : draftTarget && doc.draft ? { target_draft_id: doc.draft.draft_id, target_draft_version: doc.draft.draft_version } : {}) });
  const bodyText = JSON.stringify({ ...body(), remove_unsupported_origins: removeUnsupportedOrigins });
  const previewKey = JSON.stringify([bodyText, active.data?.revision, targetUnavailable]);
  const previewOutdated = stale || (!!preview && checkedKey !== previewKey);
  const latestKey = useRef(previewKey); latestKey.current = previewKey;
  const check = useCallback(async () => {
    const sequence = ++requestSequence.current;
    setChecking(true); setStarted(Date.now()); setError('');
    try {
      const result = await api<Preview>('portable/preview', { method: 'POST', interactive: true, body: JSON.parse(bodyText) });
      if (sequence !== requestSequence.current) return;
      if (latestKey.current !== previewKey) {
        // Keep a stale first result visible so the existing recheck effect runs.
        // Its old key and stale flag still prohibit staging until acknowledgement.
        setPreview(result); setCheckedKey(previewKey); setStale(true); return;
      }
      setPreview(result); setCheckedKey(previewKey); setRequestId(uuid()); setStale(false);
      // Nothing disappears without a word: then the question comes first, not the saving.
      if (rows && !draftTarget && result.preview_id && !result.unresolved.length && !result.configuration_issues?.length && !result.removed?.length) setBatch({ edit: { portable: { preview_id: result.preview_id } }, revision: active.data?.revision ?? 0 });
    } catch (failure) {
      if (sequence === requestSequence.current && latestKey.current === previewKey) setError(describeError(failure));
    } finally { if (sequence === requestSequence.current) setChecking(false); }
  }, [bodyText, previewKey, rows, draftTarget, active.data?.revision]);
  useEffect(() => {
    if (!preview || !previewOutdated || targetUnavailable) return;
    const timer = window.setTimeout(() => void check(), 300);
    return () => window.clearTimeout(timer);
  }, [check, previewOutdated, targetUnavailable, !!preview]);
  useEffect(() => () => { requestSequence.current++; }, []);
  const current = draftTarget ? doc.draft?.config ?? {} : exported.data ?? {};
  const assignmentSources = preview ? importFreshnessSources(preview.package.config, current) : [];
  const unchangedCount = preview ? asArray(preview.package.config.sources).filter(isObject).filter(source => source.origin !== 'manual').length - assignmentSources.length : 0;
  const editorialRows = preview?.package.editorial.filter(row => preview.editorial_changed[`${row.object.kind}:${row.object.id}`]) ?? [];
  const unchangedEditorial = preview ? preview.package.editorial.length - editorialRows.length : 0;
  const undecided = preview?.unresolved.filter(key => !resolutions[key]) ?? []; const firstConflictIndex = preview?.conflicts.indexOf(undecided[0] ?? '') ?? -1;
  const blockedReason = busy ? t('b12.staging') : checking || previewOutdated ? t('b10.previewUpdating') : error || (targetUnavailable ? t('alpha10.transfer.targetSave') : preview?.configuration_issues?.length ? t('b20.export.compatibility') : '');
  const removed = preview?.removed ?? [];
  const unconfirmed = removed.length > 0 && confirmed !== preview?.plan_digest;
  const save = async () => {
    if (!preview || previewOutdated || checking || error || targetUnavailable || preview.unresolved.length || unconfirmed) return;
    if (rows && !draftTarget) return;
    setBusy(true); setStarted(Date.now()); setError('');
    try {
    const draft = await api<Draft>('portable/stage', { method: 'POST', interactive: true, body: { ...(preview.preview_id ? { preview_id: preview.preview_id } : { ...body(), remove_unsupported_origins: removeUnsupportedOrigins, plan_digest: preview.plan_digest }), request_id: requestId } });
    await cache.invalidateQueries({ queryKey: ['registry', 'drafts'] }); if (draft.draft_id === doc.draft?.draft_id) doc.open(draft, { reload: true }); else doc.requestOpen(draft); navigate(`/changes/drafts/${encodeURIComponent(draft.draft_id)}`);
  } catch (failure) { setError(describeError(failure)); } finally { setBusy(false); } };
  const types = preview ? typeCatalog(caps.data, preview.package.config) : [];
  const fileName = (object: ObjectRef) => {
    const list = object.kind === 'contract' ? 'contracts' : 'definitions';
    const found = asArray(preview?.package.config[list]).filter(isObject).find(row => row[object.kind === 'contract' ? 'contract_id' : 'type_id'] === object.id);
    return object.kind === 'contract' ? contractTitle(found, t('ux.changes.contract')) : String(found?.display_name || t('ux.changes.read.kind.definitions'));
  };
  const removedName = (key: string) => {
    const group = key.slice(0, key.indexOf(':')); const id = key.slice(group.length + 1).replace(/@\d+$/, '');
    const row = asArray((current as Record<string, Json>)[group]).filter(isObject).find(item => Object.entries(item).some(([name, value]) => name.endsWith('_id') && value === id || name === 'class_key' && value === id || name === 'sensor_kind' && value === id));
    if (group === 'contracts') return contractTitle(row, t('ux.changes.contract'));
    return String(row?.display_name || id);
  };
  const differing = preview ? preview.conflicts.length + editorialRows.filter(row => preview.editorial_versions[`${row.object.kind}:${row.object.id}`]).length : 0;
  const removedKinds = [...removed.reduce((found, key) => found.set(kindName(key), [...found.get(kindName(key)) ?? [], removedName(key)]), new Map<string, string[]>())];
  const mode = !isContract && <Field label={t('ux.changes.read.mode')} help={adds ? t('ux.changes.read.mode.addHelp') : undefined}>{props => <Select {...props} value={onlyAdd ? 'add' : 'replace'} disabled={busy || checking} onChange={event => { setOnlyAdd(event.target.value === 'add'); setConfirmed(''); setError(''); setStale(true); }}>
    <option value="replace">{t('ux.changes.read.mode.replace')}</option><option value="add">{t('ux.changes.read.mode.add')}</option>
  </Select>}</Field>;
  const reset = () => { setOnlyAdd(false); setConfirmed(''); requestSequence.current++; setChecking(false); setStale(false); setRequestId(''); setPreview(null); setError(''); setResolutions({}); setEditorialChoices({}); setFreshnessChoices({}); setRemoveUnsupportedOrigins(false); setIntoDraft(false); };
  // Where a single contract goes; needed before and after the first look at the file.
  const target = <>
    {rows && isContract && doc.draft && <Field label={t('b40.import.target')}>{props => <Select {...props} value={intoDraft ? 'draft' : 'active'} disabled={busy || checking} onChange={event => {
      setIntoDraft(event.target.value === 'draft'); setPreview(null); setCheckedKey(''); setStale(false); setError('');
    }}><option value="active">{t('b40.import.active')}</option><option value="draft">{t('b40.import.draft')}</option></Select>}</Field>}
    {!rows && isContract && <Notice tone="info">{doc.draft ? t('alpha10.transfer.target', { name: doc.displayName || doc.draft.draft_id }) : t('alpha10.transfer.targetRequired')}{!doc.draft && <Button onClick={() => void doc.ensureDraft().catch(failure => setError(describeError(failure)))}>{t('alpha10.transfer.createTarget')}</Button>}{doc.dirty && <p>{t('alpha10.transfer.targetSave')}</p>}</Notice>}
  </>;
  return <>
    <BackLink to="/import-export">{t('ux.changes.tab.files')}</BackLink>
    <PageHead title={t('ux.changes.files.read')} sub={!preview ? t('ux.changes.read.intro') : removed.length ? t(removed.length === 1 ? 'ux.changes.read.removesOne' : 'ux.changes.read.removes', { count: removed.length }) : adds ? t('ux.changes.read.adds') : t(differing === 0 ? 'ux.changes.read.same' : differing === 1 ? 'ux.changes.read.differsOne' : 'ux.changes.read.differs', { count: differing })} />
    <Stack>
      {!preview && <Card>
        <Field label={t('alpha7.import.file')}>{p => <FileInput {...p} accept="application/json,.json" disabled={busy} onChange={async e => { const file = e.target.files?.[0]; if (!file) return; reset(); setFilename(file.name); if (file.size > 50 * 1024 * 1024) { setError(t('alpha10.transfer.tooLarge')); setFileText(''); return; } setFileText(await file.text()); }} />}</Field>
        <p className="ux-small">{filename || t('ux.changes.read.choose')}</p>
        {!!fileText && mode}
        {target}
        <Actions>
          <ButtonLink to="/import-export">{t('common.cancel')}</ButtonLink>
          <Button variant="primary" disabled={!fileText || busy || checking || targetUnavailable} onClick={() => void check()}>{t('alpha10.transfer.preview')}</Button>
        </Actions>
        {checking && <ElapsedTime since={started} />}
        {error && <Notice tone="bad">{error}</Notice>}
      </Card>}
      {preview && <section className="ux-stack" aria-live="polite">
        {!!preview.configuration_issues?.length && <Notice tone="warn"><p>{t('b20.export.compatibility')}</p><ul>{preview.configuration_issues.map((issue, index) => <li key={index}>{issue.message}</li>)}</ul>{preview.can_correct_origins && <label><input type="checkbox" checked={removeUnsupportedOrigins} onChange={e => { setRemoveUnsupportedOrigins(e.target.checked); setStale(true); }} /> {t('b20.export.correct')}</label>}</Notice>}
        {removed.length > 0 && <Card className="border-warn">
          <h2 className="ux-big text-warn">{t(removed.length === 1 ? 'ux.changes.read.removedOne' : 'ux.changes.read.removed', { count: removed.length })}</h2>
          <p>{t('ux.changes.read.removedText')}</p>
          <details><summary>{t('ux.changes.read.removedList')}</summary>{removedKinds.map(([kind, names]) => <section key={kind}><h3 className="ux-h2">{kind} · {names.length}</h3><ul>{names.map((name, index) => <li key={index} className="break-words">{name}</li>)}</ul></section>)}</details>
          <label className="flex items-start gap-3"><input type="checkbox" checked={!unconfirmed} disabled={previewOutdated || checking} onChange={event => setConfirmed(event.target.checked ? preview.plan_digest : '')} /> {t(removed.length === 1 ? 'ux.changes.read.confirmRemoveOne' : 'ux.changes.read.confirmRemove', { count: removed.length })}</label>
          {rows && !draftTarget && <Actions><Button variant="primary" disabled={unconfirmed || previewOutdated || checking || !!error || !preview.preview_id || preview.unresolved.length > 0 || !!preview.configuration_issues?.length} onClick={() => setBatch({ edit: { portable: { preview_id: preview.preview_id! } }, revision: active.data?.revision ?? 0 })}>{t('ux.changes.read.continue')}</Button></Actions>}
        </Card>}
        {mode}
        {adds && preview.conflicts.length > 0 && <Notice tone="info">{t('ux.changes.read.kept', { count: preview.conflicts.length })}</Notice>}
        {!adds && preview.conflicts.length > 0 && <section aria-label={t('b12.conflicts', { count: preview.conflicts.length })} className="ux-stack">
          {!isContract && preview.conflicts.length > 1 && <div><Button disabled={busy || checking || targetUnavailable} onClick={() => { setResolutions(previous => ({ ...previous, ...Object.fromEntries(preview.conflicts.map(key => [key, 'file' as const])) })); setError(''); setStale(true); }}>{t('b17.allConflictsFile')}</Button></div>}
          {preview.conflicts.map((key, index) => {
            const known = objectDifference(key, current, preview.package.config, types);
            const resolution = resolutions[key];
            return <Card key={key} id={`import-conflict-${index}`} tabIndex={-1} className="scroll-mt-4">
              <h2 className="ux-big">{known.name || kindName(key)}</h2>
              <p>{known.text ? t('ux.changes.read.inFile', { text: known.text }) : t('ux.changes.read.otherInFile')}</p>
              <Field label={t('ux.changes.read.which')}>{p => <Select {...p} value={resolution === 'keep' ? 'keep' : resolution === 'file' ? 'file' : typeof resolution === 'object' ? 'new' : ''} onChange={e => { setResolutions(previous => { const next = { ...previous }; if (!e.target.value) delete next[key]; else next[key] = e.target.value === 'keep' ? 'keep' : e.target.value === 'file' ? 'file' : { new_id: '' }; return next; }); setError(''); setStale(true); }}>
                <option value="">{t('ux.changes.read.decide')}</option>
                <option value="keep">{t('ux.changes.read.keep')}</option>
                {!isContract && <option value="file">{t('ux.changes.read.take')}</option>}
                {!key.startsWith('catalog-entry:') && <option value="new">{t('ux.changes.read.copy')}</option>}
              </Select>}</Field>
              {typeof resolution === 'object' && <Field label={t('alpha10.transfer.newId')}>{p => <Input {...p} value={resolution.new_id} onChange={e => { setResolutions(previous => ({ ...previous, [key]: { new_id: e.target.value } })); setError(''); setStale(true); }} />}</Field>}
              <details className="ux-small"><summary>{t('ux.changes.read.technical')}</summary><p className="break-all">{key}</p></details>
            </Card>;
          })}
        </section>}
        {!adds && editorialRows.length > 0 && <section aria-label={t('alpha10.transfer.metadata')} className="ux-stack">
          {editorialRows.some(row => preview.editorial_versions[`${row.object.kind}:${row.object.id}`]) && editorialRows.length > 1 && <div><Button disabled={busy || checking || targetUnavailable} onClick={() => { setEditorialChoices(previous => ({ ...previous, ...Object.fromEntries(editorialRows.filter(row => preview.editorial_versions[`${row.object.kind}:${row.object.id}`]).map(row => [`${row.object.kind}:${row.object.id}`, 'file'])) })); setError(''); setStale(true); }}>{t('b17.allEditorialFile')}</Button></div>}
          {editorialRows.map(row => {
            const key = `${row.object.kind}:${row.object.id}`;
            const object = row.object as ObjectRef; const before = editorial.item(object);
            return <Card key={key}>
              <h2 className="ux-big">{fileName(object)}</h2>
              <p>{t('ux.changes.read.inFile', { text: placeText(row) })}</p>
              {!!preview.editorial_versions[key] && <p className="ux-small">{t('ux.changes.read.until', { text: placeText(before) })}</p>}
              {preview.editorial_versions[key] ? <Field label={t('ux.changes.read.which')}>{p => <Select {...p} value={editorialChoices[key] ?? 'keep'} onChange={e => { setEditorialChoices(previous => ({ ...previous, [key]: e.target.value })); setError(''); setStale(true); }}><option value="keep">{t('ux.changes.read.keep')}</option><option value="file">{t('ux.changes.read.take')}</option></Select>}</Field> : <p className="ux-small">{t('alpha10.transfer.newMetadata')}</p>}
              <details className="ux-small"><summary>{t('ux.changes.read.technical')}</summary><p>{t(row.object.kind === 'contract' ? 'b12.contract' : 'b12.template', { id: row.object.id })}</p></details>
            </Card>;
          })}
        </section>}
        <Card>
          {(assignmentSources.length > 0 || unchangedCount > 0) && <h2 className="ux-h2">{t('b4.assignImport')}</h2>}
          {assignmentSources.length > 0 && <><p>{t('b10.optionalKind')}</p><FreshnessAssignment config={preview.package.config} target={preview.config} sourceIds={assignmentSources.map(source => String(source.source_id))} choices={freshnessChoices} onChange={next => { setFreshnessChoices(next); setError(''); setStale(true); }} /></>}
          {unchangedCount > 0 && <p>{t('b10.unchangedSources', { count: unchangedCount })}</p>}
          {!previewOutdated && preview.freshness_changed_sources && <p>{t(preview.freshness_changed_sources.length === 1 ? 'b4.fileChangeOne' : 'b4.fileChanges', { count: preview.freshness_changed_sources.length })}</p>}
          {unchangedEditorial > 0 && <p>{t('b12.unchangedEditorial', { count: unchangedEditorial })}</p>}
          {!!preview.catalog_migrations?.length && <Notice tone="warn"><h2>{t('b22.interface.migration')}</h2><p>{t('b22.interface.preserve')}</p><ul>{preview.catalog_migrations.map((row, index) => <li key={row.catalog_id}>{t('b22.interface.catalogCount', { n: index + 1, count: row.entries })}</li>)}</ul></Notice>}
          {!!preview.display_name_changes?.length && <section aria-label={t('b14.import.names')}><h2 className="ux-h2">{t('b14.import.names')}</h2><ul>{preview.display_name_changes.map(change => <li key={change.id}>{t('b14.import.rename', { before: change.before || change.id, after: change.after || change.id })}</li>)}</ul></section>}
          {(preview.package as { legacy?: boolean }).legacy && <Notice tone="info">{t('alpha10.transfer.legacy')}</Notice>}
          {target}
          {checking && <ElapsedTime since={started} />}
          <div className="ux-actions sticky bottom-0 z-10 bg-panel py-2">
            <ButtonLink to="/import-export">{t('common.cancel')}</ButtonLink>
            <Button variant={rows && !draftTarget ? 'primary' : 'secondary'} disabled={busy || checking || targetUnavailable} onClick={() => void check()}>{t(checking ? 'b12.checking' : rows && !draftTarget ? 'ux.changes.read.check' : 'b12.recheck')}</Button>
            {(!rows || draftTarget) && <Button variant="primary" aria-describedby="import-stage-reason" disabled={busy || checking || previewOutdated || !!error || targetUnavailable || preview.unresolved.length > 0 || unconfirmed} onClick={() => void save()}>{t(rows ? 'b39.preview.save' : 'alpha10.transfer.stage')}</Button>}
            <div id="import-stage-reason" className="text-sm">
              {error ? <Notice tone="bad">{error}<p>{t('b10.previewFailed')}</p></Notice> : <>{blockedReason && <p role="status">{blockedReason}</p>}{/* Stays while the preview refreshes, so a click on it always arrives. */}{!busy && undecided.length > 0 && <a className="underline" href={`#import-conflict-${firstConflictIndex}`} onClick={event => { event.preventDefault(); const first = document.getElementById(`import-conflict-${firstConflictIndex}`); first?.scrollIntoView({ block: 'center' }); first?.focus(); }}>{t(undecided.length === 1 ? 'b12.unresolvedOne' : 'b12.unresolved', { count: undecided.length })}</a>}</>}
            </div>
          </div>
          <details className="ux-small"><summary>{t('ux.changes.read.more')}</summary>
            <p>{t('alpha10.transfer.counts', { added: preview.added, reused: preview.reused, conflicts: preview.conflicts.length })}</p>
            <p>{t('alpha10.transfer.contents', { n: preview.catalog_entries ?? 0, metadata: preview.editorial_entries ?? 0 })}</p>
            <p>{t('alpha10.transfer.addresses')}</p>
            <p>{t(rows && !draftTarget ? 'b38.batch.description' : 'alpha10.transfer.draftHelp')}</p>
          </details>
        </Card>
        <div><TextButton onClick={() => { reset(); setFileText(''); setFilename(''); }}>{t('ux.changes.read.other')}</TextButton></div>
      </section>}
      {!preview && <Card>
        <p>{t('ux.changes.read.titlesOnly')}</p>
        <div><TitleImport /></div>
      </Card>}
    </Stack>
    {batch && <BatchSaveDialog edit={batch.edit} revision={batch.revision} onClose={() => setBatch(null)} onSaved={() => {
      setBatch(null); setPreview(null); setFileText(''); setFilename('');
    }} />}
  </>;
}
