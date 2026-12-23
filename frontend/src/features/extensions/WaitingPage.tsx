import { useQueryClient } from '@tanstack/react-query';
import { Ban, Check, CircleHelp, CircleX, Clock, FlaskConical, Lock, ShieldCheck, Waypoints, type LucideIcon } from 'lucide-react';
import { useRef, useState } from 'react';
import { useParams } from 'react-router';
import { StateCard } from '@/components/StateCard';
import { Actions, BackLink, ButtonLink, Card, Grid, PageHead, Row, Rows, Stack, TextButton, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/dialog';
import { Notice, Spinner } from '@/components/ui/layout';
import { extensions } from '@/features/changes/library';
import { t } from '@/i18n';
import { uuid } from '@/lib/uuid';
import { clockOf, whenText } from '@/lib/when';
import { contractName, EffectsView, gapLines, protectionLines } from './EffectsView';
import { accessName, cardKind, cardNames, refusalText, useOverview, type Card as Waiting, type CardKind, type Overview } from './server';

export const CARD_ICON: Record<CardKind, LucideIcon> = { locked: Ban, failed: CircleX, gaps: CircleHelp, protected: Lock, limit: Clock, ready: Check };

/** What is to happen, in one sentence: which blueprint, which edition, for whom. */
export function intent(card: Waiting): string {
  if (card.remove) return t('ux.decide.intent.remove', { names: card.remove.map(id => contractName(card, id)).join(', ') });
  const version = Number(card.target.split('@')[1]);
  const names = cardNames(card); const name = card.form.text.name || t('ux.decide.unnamed');
  if (!version) return t('ux.decide.intent.broken', { name });
  return names.length ? t('ux.decide.intent.for', { name, version, names: names.join(', ') }) : t('ux.decide.intent.store', { name, version });
}
export function cardLine(card: Waiting, overview: Overview): string {
  const kind = cardKind(card, overview.budget);
  const what = kind === 'failed' ? card.failure?.message ?? intent(card) : kind === 'limit' ? t('ux.decide.used', { count: overview.budget.used }) : intent(card);
  return t('ux.decide.line', { access: accessName(card.origin), what });
}

function List({ overview }: { overview: Overview }) {
  return <>
    <BackLink to="/changes/drafts">{t('ux.decide.backChanges')}</BackLink>
    <PageHead title={t('ux.decide.waiting')} sub={t('ux.decide.intro')} />
    <div className="ux-stack max-w-[640px]">
      {overview.pending.length ? <Rows>{overview.pending.map(card => { const kind = cardKind(card, overview.budget); return <Row key={card.pending_id} icon={CARD_ICON[kind]}
        title={t(`ux.decide.row.${kind}`)} sub={cardLine(card, overview)} to={`/changes/waiting/${card.pending_id}`} />; })}</Rows>
        : <Card><p>{t('ux.decide.none')}</p></Card>}
      <div className="text-center"><TextLink to="/changes/ai">{t('ux.decide.history')}</TextLink></div>
    </div>
  </>;
}

function Decision({ card, overview }: { card: Waiting; overview: Overview }) {
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [said, setSaid] = useState('');
  const [closed, setClosed] = useState<'accepted' | 'rejected'>();
  const [rejecting, setRejecting] = useState(false);
  // One request per seen state: a repeated click after a lost answer switches nothing twice.
  const request = useRef<{ seen: number; id: string }>(null);
  const kind = cardKind(card, overview.budget);
  const blocked = kind === 'failed' || kind === 'locked';
  const act = async (fn: () => Promise<void>) => {
    setBusy(true); setError(''); setSaid('');
    try { await fn(); } catch (failure) { setError(refusalText(failure)); }
    finally { setBusy(false); void client.invalidateQueries(); }
  };
  const accept = () => act(async () => {
    if (request.current?.seen !== card.display_revision) request.current = { seen: card.display_revision, id: uuid() };
    const result = await extensions<{ pending_id?: string; failure?: { message: string } }>('accept', { pending_id: card.pending_id, display_revision: card.display_revision, request_id: request.current.id });
    if (result.pending_id) setSaid(result.failure?.message ?? t('ux.decide.changed'));
    else setClosed('accepted');
  });
  const tryOut = () => act(async () => {
    const result = await extensions<{ failure?: { message: string } }>('recheck', { pending_id: card.pending_id, display_revision: card.display_revision });
    setSaid(result.failure?.message ?? t('ux.decide.rechecked'));
  });
  const reject = () => act(async () => {
    setRejecting(false);
    await extensions('reject', { pending_id: card.pending_id, display_revision: card.display_revision });
    setClosed('rejected');
  });
  if (closed) return <Closed outcome={closed} />;
  const known = card.target && overview.versions.some(row => row.id === card.target.split('@')[0]?.replace('tool:', ''));
  return <>
    <BackLink to="/changes/waiting">{t('ux.decide.waiting')}</BackLink>
    <PageHead title={t(`ux.decide.title.${kind}`)} sub={t('ux.decide.prepared', { when: whenText(card.at, Date.now()), access: accessName(card.origin) })} />
    <Grid>
      <Stack>
        <Card>
          <h2 className="ux-h2">{t('ux.decide.what')}</h2>
          <p>{intent(card)}</p>
          {card.reason && <p className="ux-small">{t('ux.decide.reason', { reason: card.reason })}</p>}
          {kind === 'failed' && <><p className="text-bad">{card.failure?.message}</p><p>{t('ux.decide.note.failed')}</p></>}
          {kind === 'locked' && <p className="text-bad">{t('ux.decide.note.locked')}</p>}
          {kind === 'gaps' && <>{gapLines(card).map(line => <p key={line} className="text-warn">{line}</p>)}<p>{t('ux.decide.note.gaps')}</p></>}
          {(kind === 'protected' || kind === 'gaps') && card.effects.protected_change && <>{protectionLines(card).map(line => <p key={line} className="text-warn">{line}</p>)}<p>{t('ux.decide.note.protected')}</p></>}
          {kind === 'limit' && <><p className="text-warn">{t('ux.decide.note.limit', { time: clockOf(overview.budget.next_at!) })}</p><p>{t('ux.decide.note.noLater')}</p></>}
          {kind === 'ready' && <p className="text-ok">{t('ux.decide.passed')}</p>}
          {card.changes?.length && !said ? <p className="text-warn" role="status">{t('ux.decide.changed')}</p> : null}
          {said && <p role="status">{said}</p>}
          {error && <Notice tone="bad">{error}</Notice>}
          <Actions>
            <ButtonLink to="/changes/waiting">{t('ux.decide.later')}</ButtonLink>
            <Button variant={kind === 'failed' ? 'secondary' : 'primary'} disabled={busy || blocked} onClick={() => void accept()}>{t('ux.decide.activate')}</Button>
            {kind === 'failed' && known && <ButtonLink primary to="/settings/extensions">{t('ux.decide.fix')}</ButtonLink>}
          </Actions>
          <div><TextButton disabled={busy} onClick={() => setRejecting(true)}>{t('ux.decide.reject')}</TextButton></div>
        </Card>
      </Stack>
      <Stack>
        <Rows>
          {kind !== 'failed' && <Row icon={Waypoints} title={t('ux.decide.effects')} to={`/changes/waiting/${card.pending_id}/effects`} />}
          {!blocked && <Row icon={FlaskConical} title={t('ux.decide.try')} sub={t('ux.decide.tryHelp')} onClick={() => void tryOut()} />}
          <Row icon={ShieldCheck} title={t('ux.decide.restrict')} to="/settings/keys" />
        </Rows>
      </Stack>
    </Grid>
    <ConfirmDialog open={rejecting} onOpenChange={setRejecting} title={t('ux.decide.rejectTitle')} description={t('ux.decide.rejectHelp')} confirmLabel={t('ux.decide.reject')} tone="danger" busy={busy} onConfirm={() => void reject()} />
  </>;
}

function Closed({ outcome }: { outcome: 'accepted' | 'rejected' | 'gone' }) {
  return <>
    <BackLink to="/changes/waiting">{t('ux.decide.waiting')}</BackLink>
    <StateCard title={t(`ux.decide.closed.${outcome}`)} text={t(`ux.decide.closed.${outcome}Text`)}>
      <ButtonLink primary to="/changes/waiting">{t('ux.decide.more')}</ButtonLink>{outcome === 'accepted' && <ButtonLink to="/changes/ai">{t('ux.decide.history')}</ButtonLink>}
    </StateCard>
  </>;
}

export default function WaitingPage() {
  const { pendingId, part } = useParams();
  const overview = useOverview();
  // The decision page keeps its own outcome, so a card that left the list is still answered here.
  const [last, setLast] = useState<Waiting>();
  const found = overview.data?.pending.find(card => card.pending_id === pendingId);
  if (found && found !== last) setLast(found);
  if (overview.isError) return <Notice tone="bad">{refusalText(overview.error)}</Notice>;
  if (!overview.data) return <Spinner />;
  if (!pendingId) return <List overview={overview.data} />;
  const card = found ?? (last?.pending_id === pendingId ? last : undefined);
  if (!card) return <Closed outcome="gone" />;
  if (part === 'effects') return <>
    <BackLink to={`/changes/waiting/${card.pending_id}`}>{t(`ux.decide.title.${cardKind(card, overview.data.budget)}`)}</BackLink>
    <PageHead title={t('ux.decide.effectsTitle')} sub={intent(card)} />
    <EffectsView plan={card}><Actions><ButtonLink primary to={`/changes/waiting/${card.pending_id}`}>{t('ux.decide.decide')}</ButtonLink></Actions></EffectsView>
  </>;
  return <Decision key={card.pending_id} card={card} overview={overview.data} />;
}
