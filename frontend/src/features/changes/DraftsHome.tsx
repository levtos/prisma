import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Check, Hand, History, Pencil } from 'lucide-react';
import { Actions, Card, Grid, Hero, Row, Rows, Section, Stack, TextButton, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/dialog';
import { Notice, Spinner } from '@/components/ui/layout';
import { CreateDraftDialog } from '@/features/authoring/CreateDraftDialog';
import { draftLabel } from '@/features/authoring/DraftBar';
import { useWorkingDocument } from '@/features/authoring/WorkingDocument';
import { SelfSwitching } from '@/features/extensions/SelfSwitching';
import { currentDraft } from '@/features/registry/authoring';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { useActiveRevision, useDraftMutations, useDrafts, useRevisions } from '@/lib/queries';
import type { DraftSummary } from '@/lib/types';
import { ChangesHead } from './ChangesHead';
import { stateDay, stateTime } from './words';

const DONE_SHOWN = 5;
export const draftPage = (id: string) => `/changes/drafts/${encodeURIComponent(id)}`;

export default function DraftsHome() {
  const now = Date.now();
  const active = useActiveRevision();
  const revisions = useRevisions();
  const drafts = useDrafts();
  const completed = useDrafts('completed');
  const doc = useWorkingDocument();
  const { remove } = useDraftMutations();
  const navigate = useNavigate();
  const [creating, setCreating] = useState(false);
  const [cleanup, setCleanup] = useState<Set<string> | null>(null);
  const [cleaning, setCleaning] = useState(false);
  const [error, setError] = useState('');
  const [allDone, setAllDone] = useState(false);
  const revision = active.data?.revision ?? 0;
  const open = drafts.data ?? [];
  const done = [...completed.data ?? []].sort((a, b) => Date.parse(b.updated_at ?? '') - Date.parse(a.updated_at ?? ''));
  const current = (draft: DraftSummary) => currentDraft(draft, active.isSuccess ? revision : undefined);
  const basis = (draft: DraftSummary) => {
    if (!draft.base_revision) return t('ux.changes.drafts.noBasis');
    const day = stateDay(revisions.data?.find(row => row.revision === draft.base_revision)?.created_at, now);
    return t(current(draft) ? 'ux.changes.drafts.current' : 'ux.changes.drafts.stale', { day });
  };
  // A draft with unsaved input is never offered for deleting.
  const removable = open.filter(draft => !(doc.dirty && doc.draft?.draft_id === draft.draft_id));
  const clean = async () => {
    setCleaning(true); setError('');
    try {
      for (const draft of removable.filter(row => cleanup?.has(row.draft_id))) {
        await remove.mutateAsync(draft);
        if (doc.draft?.draft_id === draft.draft_id) doc.close();
      }
    } catch (failure) { setError(describeError(failure)); }
    finally { setCleaning(false); setCleanup(null); }
  };

  return <>
    <ChangesHead current="drafts" />
    {error && <Notice tone="bad" className="mb-4">{error}</Notice>}
    <Grid>
      <Stack>
        <SelfSwitching />
        <Card>
          {active.isPending ? <Spinner /> : active.data ? <>
            <Hero as="h2" sub={t('ux.changes.drafts.applies')}>{stateTime(active.data.created_at, now)}</Hero>
            <div><TextLink to="/changes/versions">{t('ux.changes.drafts.compare')}</TextLink></div>
          </> : <Hero as="h2" sub={t('ux.changes.drafts.noStateHelp')}>{t('ux.changes.drafts.noState')}</Hero>}
        </Card>
        <Section title={t('ux.changes.drafts.open')}>
          {drafts.isPending ? <Card><Spinner /></Card> : drafts.isError ? <Card role="alert"><p>{describeError(drafts.error)}</p></Card>
            : !open.length ? <Card><p>{t('ux.changes.drafts.none')}</p></Card>
              : <Rows>{open.map(draft => <Row key={draft.draft_id} icon={Pencil} title={draftLabel(draft)} sub={basis(draft)} to={draftPage(draft.draft_id)} />)}</Rows>}
          <Actions>
            <Button variant="primary" disabled={open.length >= 100} disabledReason={t('alpha7.import.limit')} onClick={() => setCreating(true)}>{t('ux.changes.drafts.new')}</Button>
            {removable.length > 0 && <Button onClick={() => setCleanup(new Set(removable.filter(draft => active.isSuccess && !current(draft)).map(draft => draft.draft_id)))}>{t('ux.changes.drafts.cleanup')}</Button>}
          </Actions>
        </Section>
      </Stack>
      <Stack>
        <Rows>
          <Row icon={Hand} title={t('ux.changes.drafts.waiting')} sub={t('ux.changes.drafts.waitingSub')} to="/changes/waiting" />
          <Row icon={History} title={t('ux.changes.drafts.ai')} sub={t('ux.changes.drafts.aiSub')} to="/changes/ai" />
        </Rows>
        <Section title={t('ux.changes.drafts.done')}>
          {completed.isPending ? <Card><Spinner /></Card> : !done.length ? <Card><p>{t('ux.changes.drafts.noneDone')}</p></Card>
            : <Rows>{(allDone ? done : done.slice(0, DONE_SHOWN)).map(draft => <Row key={draft.draft_id} icon={Check} title={draftLabel(draft)}
              sub={t('ux.changes.drafts.taken', { time: stateTime(revisions.data?.find(row => row.revision === draft.completed_revision)?.created_at ?? draft.updated_at, now) })} to={draftPage(draft.draft_id)} />)}</Rows>}
          {!allDone && done.length > DONE_SHOWN && <div><TextButton onClick={() => setAllDone(true)}>{t('ux.changes.drafts.allDone', { count: done.length })}</TextButton></div>}
        </Section>
        <div><TextLink to="/changes/all/drafts">{t('ux.changes.all')}</TextLink></div>
      </Stack>
    </Grid>
    <CreateDraftDialog compact open={creating} onOpenChange={setCreating} onCreated={draft => navigate(draftPage(draft.draft_id))} />
    <ConfirmDialog open={cleanup !== null} onOpenChange={shown => !shown && !cleaning && setCleanup(null)} title={t('ux.changes.cleanup.title')} description={t('ux.changes.cleanup.help')}
      confirmLabel={t('ux.changes.cleanup.confirm')} tone="danger" busy={cleaning} confirmDisabled={!cleanup?.size} onConfirm={() => void clean()}>
      <div className="flex flex-col items-start gap-2">{removable.map(draft => <label key={draft.draft_id} className="flex min-h-11 items-center gap-3">
        <input type="checkbox" className="h-5 w-5 accent-accent" checked={cleanup?.has(draft.draft_id) ?? false} onChange={event => setCleanup(chosen => { const next = new Set(chosen); if (event.target.checked) next.add(draft.draft_id); else next.delete(draft.draft_id); return next; })} />
        <span>{t('ux.changes.cleanup.row', { name: draftLabel(draft), basis: basis(draft) })}</span>
      </label>)}</div>
    </ConfirmDialog>
  </>;
}
