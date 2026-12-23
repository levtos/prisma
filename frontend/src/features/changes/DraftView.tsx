import { useMemo, useState } from 'react';
import { Navigate, useLocation, useNavigate, useParams } from 'react-router';
import { Redo2, Undo2 } from 'lucide-react';
import { PageLoading } from '@/components/PageLoading';
import { Actions, BackLink, ButtonLink, Card, Grid, Hero, PageHead, Row, Rows, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { ConfirmDialog, Dialog } from '@/components/ui/dialog';
import { Notice } from '@/components/ui/layout';
import { typeCatalog } from '@/features/authoring/catalog';
import { CreateDraftDialog } from '@/features/authoring/CreateDraftDialog';
import { draftLabel } from '@/features/authoring/DraftBar';
import { useWorkingDocument } from '@/features/authoring/WorkingDocument';
import { ActivateDialog } from '@/features/registry/ActivationDialogs';
import { currentDraft } from '@/features/registry/authoring';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { useActiveRevision, useCapabilities, useDraftMutations, useRevisions } from '@/lib/queries';
import type { Draft } from '@/lib/types';
import { draftPage } from './DraftsHome';
import { useOpenDraft } from './useOpenDraft';
import { changeLines, changeSummary, stateDay, type ChangeLine } from './words';

export function ChangeRows({ lines, linked = true }: { lines: ChangeLine[]; linked?: boolean }) {
  return <Rows>{lines.map(line => <Row key={line.key} title={line.title} sub={line.sub} to={linked ? line.to : undefined} />)}</Rows>;
}

const Back = () => <BackLink to="/changes/drafts">{t('ux.changes.back.drafts')}</BackLink>;

export default function DraftView() {
  const { draftId = '' } = useParams();
  const query = useLocation().search;
  const doc = useWorkingDocument();
  const { server, isOpen, blocked } = useOpenDraft(draftId);
  const active = useActiveRevision();
  const revisions = useRevisions();
  const caps = useCapabilities();
  const { remove } = useDraftMutations();
  const navigate = useNavigate();
  const [dialog, setDialog] = useState<'save' | 'leave' | 'copy' | 'discard' | null>(null);
  const [saved, setSaved] = useState(false);
  const [target, setTarget] = useState<Draft | null>(null);
  const [error, setError] = useState('');
  const config = isOpen ? doc.config : target?.config ?? server.data?.config ?? null;
  const types = useMemo(() => typeCatalog(caps.data, config), [caps.data, config]);
  const lines = useMemo(() => config ? changeLines(active.data?.config ?? {}, config, types) : [], [active.data, config, types]);
  const unsaved = useMemo(() => dialog === 'save' && doc.draft && doc.config ? changeLines(doc.draft.config, doc.config, types) : [], [dialog, doc.draft, doc.config, types]);

  if (new URLSearchParams(query).get('continue') === '1') return <Navigate to={`${draftPage(draftId)}/conflict`} replace />;
  if (server.isError && !isOpen) return <><Back /><PageHead title={t('ux.changes.draft.gone')} sub={t('ux.changes.draft.goneSub')} /></>;
  if (blocked) return <><Back /><PageHead title={t('ux.changes.draft.blocked')} sub={t('ux.changes.draft.blockedSub', { name: doc.draft ? draftLabel(doc.draft) : '' })} />
    <Actions><ButtonLink primary to={draftPage(doc.draft?.draft_id ?? '')}>{t('ux.changes.draft.there')}</ButtonLink><ButtonLink to={`${draftPage(draftId)}/all`}>{t('ux.changes.all')}</ButtonLink></Actions></>;

  const draft = isOpen ? doc.draft : target ?? server.data;
  const lifecycle = server.data?.lifecycle ?? 'open';
  if (lifecycle !== 'open' && !target && server.data) return <><Back />
    <PageHead title={draftLabel(server.data)} sub={t(lifecycle === 'completed' ? 'ux.changes.draft.completed' : 'ux.changes.draft.continued')} />
    <Actions>
      {lifecycle === 'completed' ? <ButtonLink primary to={`/changes/all/versions?revision=${server.data.completed_revision}`} onClick={doc.close}>{t('ux.changes.draft.seeState')}</ButtonLink>
        : <ButtonLink primary to={draftPage(server.data.continued_to_draft_id ?? '')}>{t('ux.changes.draft.there')}</ButtonLink>}
      <ButtonLink to={`${draftPage(draftId)}/all`}>{t('ux.changes.all')}</ButtonLink>
    </Actions></>;
  if (!draft || !config || !isOpen && !target) return <PageLoading title={t('alpha7.nav.drafts')} description={t('ux.changes.intro')} />;

  const current = currentDraft(server.data ?? draft, active.data?.revision ?? 0);
  const name = draftLabel({ draft_id: draft.draft_id, display_name: doc.displayName || draft.display_name });
  const basisDay = stateDay(revisions.data?.find(row => row.revision === draft.base_revision)?.created_at, Date.now());
  const takeOver = () => setTarget(doc.draft);
  const save = async (): Promise<boolean> => {
    setError('');
    const outcome = await doc.save();
    if (outcome === 'saved') return true;
    // A conflict asks its own question (DraftBar); only a plain failure is told here.
    if (outcome === 'error') setError(doc.saveError ?? t('ux.changes.draft.saveFailed'));
    return false;
  };
  const leave = () => { setDialog(null); doc.close(); navigate('/changes/drafts'); };
  const discard = () => remove.mutate(draft, {
    onSuccess: leave,
    onError: failure => { setError(describeError(failure)); setDialog(null); },
  });

  return <>
    <Back />
    {saved && !doc.dirty ? <>
      <PageHead title={t('ux.changes.saved.title')} sub={t('ux.changes.saved.sub')} />
      <Card>
        <Hero as="h2" sub={t('ux.changes.saved.help')}>{changeSummary(lines)}</Hero>
        <Actions><Button onClick={leave}>{t('ux.changes.draft.close')}</Button><Button variant="primary" onClick={() => current ? takeOver() : navigate(`${draftPage(draftId)}/conflict`)}>{t('ux.changes.saved.review')}</Button></Actions>
      </Card>
    </> : <>
      <PageHead title={name} sub={t(current ? 'ux.changes.draft.basis' : 'ux.changes.draft.basisStale', { day: basisDay })} />
      <Actions className="mb-6">
        {/* The grey button says enough to the eye; the reason is still read aloud. */}
        <Button disabled={!doc.canUndo} aria-describedby={doc.canUndo ? undefined : 'no-undo'} onClick={doc.undo}><Undo2 size={16} aria-hidden="true" />{t('ux.changes.draft.undo')}</Button>
        <Button disabled={!doc.canRedo} aria-describedby={doc.canRedo ? undefined : 'no-redo'} onClick={doc.redo}><Redo2 size={16} aria-hidden="true" />{t('ux.changes.draft.redo')}</Button>
        <span id="no-undo" className="sr-only">{t('ux.changes.draft.nothingToUndo')}</span><span id="no-redo" className="sr-only">{t('ux.changes.draft.nothingToRedo')}</span>
        <Button onClick={() => doc.dirty ? setDialog('leave') : leave()}>{t('ux.changes.draft.close')}</Button>
      </Actions>
      {error && <Notice tone="bad" className="mb-4">{error}</Notice>}
      <Grid>
        <Stack>
          <Card>
            {lines.length ? <ChangeRows lines={lines} /> : <p>{t('ux.changes.draft.empty')}</p>}
            <p className="ux-small">{t(doc.dirty ? 'ux.changes.draft.unsaved' : 'ux.changes.draft.stored')}</p>
            <Actions>
              <Button variant="primary" disabled={!doc.dirty && !lines.length} disabledReason={t('ux.changes.draft.nothingChanged')}
                onClick={() => doc.dirty ? setDialog('save') : current ? takeOver() : navigate(`${draftPage(draftId)}/conflict`)}>{t('ux.changes.draft.check')}</Button>
              <TextLink to={`${draftPage(draftId)}/all`}>{t('ux.changes.all')}</TextLink>
            </Actions>
          </Card>
        </Stack>
        <Stack>
          <Rows>
            <Row title={t('ux.changes.draft.rebase')} sub={current ? t('ux.changes.draft.rebaseNotNeeded') : undefined} to={current ? undefined : `${draftPage(draftId)}/conflict`} />
            <Row title={t('ux.changes.draft.takeSaved')} sub={current ? undefined : t('ux.changes.draft.rebaseFirst')} onClick={current ? takeOver : undefined} />
            <Row title={t('ux.changes.draft.copy')} onClick={() => setDialog('copy')} />
            <Row title={t('ux.changes.draft.discard')} onClick={() => setDialog('discard')} />
          </Rows>
        </Stack>
      </Grid>
    </>}

    <Dialog open={dialog === 'save'} onOpenChange={shown => !shown && setDialog(null)} title={t('ux.changes.save.title')} footer={<>
      <Button onClick={() => setDialog(null)}>{t('common.cancel')}</Button>
      <Button variant="primary" disabled={doc.saving} onClick={() => void save().then(ok => { setDialog(null); if (ok) setSaved(true); })}>{t('ux.changes.save.confirm')}</Button>
    </>}>
      <Stack><ChangeRows lines={unsaved} linked={false} /><p>{t('ux.changes.save.help')}</p></Stack>
    </Dialog>
    <Dialog open={dialog === 'leave'} onOpenChange={shown => !shown && setDialog(null)} title={t('ux.changes.leave.title')} description={t('ux.changes.leave.help')} footer={<>
      <Button onClick={() => setDialog(null)}>{t('ux.changes.leave.stay')}</Button>
      <Button onClick={leave}>{t('ux.changes.leave.discard')}</Button>
      <Button variant="primary" disabled={doc.saving} onClick={() => void save().then(ok => { if (ok) leave(); else setDialog(null); })}>{t('ux.changes.leave.save')}</Button>
    </>} />
    {dialog === 'copy' && <CreateDraftDialog compact open onOpenChange={shown => !shown && setDialog(null)} copyOf={{ config, name }} onCreated={created => navigate(draftPage(created.draft_id))} />}
    <ConfirmDialog open={dialog === 'discard'} onOpenChange={shown => !shown && setDialog(null)} title={t('ux.changes.discard.title')} description={t('ux.changes.discard.help', { name })}
      confirmLabel={t('ux.changes.draft.discard')} tone="danger" busy={remove.isPending} onConfirm={discard} />
    {target && <ActivateDialog draft={target} open onOpenChange={shown => { if (!shown) { setTarget(null); setSaved(false); void server.refetch(); } }}
      plain={<ChangeRows lines={changeLines(active.data?.config ?? {}, target.config, types)} linked={false} />} />}
  </>;
}
