import { useNavigate, useParams } from 'react-router';
import { PageLoading } from '@/components/PageLoading';
import { Actions, BackLink, Card, Grid, PageHead, Row, Rows, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { draftLabel } from '@/features/authoring/DraftBar';
import { asArray, str } from '@/features/authoring/model';
import { contractTitle } from '@/features/contracts/presentation';
import { readable, useContinuation, type Conflict } from '@/features/registry/ContinuationDialog';
import { t } from '@/i18n';
import { fieldLabel } from '@/i18n/codes';
import { durationText } from '@/lib/duration';
import { isObject } from '@/lib/json';
import type { Draft, Registry } from '@/lib/types';
import { draftPage } from './DraftsHome';
import { useOpenDraft } from './useOpenDraft';

const LISTS: Record<string, string> = { contracts: 'contract_id', sources: 'source_id', bindings: 'binding_id' };

/** "Flurlicht · Nachlaufzeit": the object and the value the two sides disagree about. */
function subject(conflict: Conflict, config: Registry): string {
  const parts = conflict.path.split('/');
  const list = parts[1] ?? ''; const id = parts[2] ?? '';
  const row = asArray(config[list]).filter(isObject).find(item => str(item[LISTS[list] ?? 'id']) === id);
  const object = list === 'contracts' && row ? contractTitle(row, id) : str(row?.display_name);
  const field = parts.at(-1) === 'freshness_selection' ? t('b4.title') : fieldLabel(parts.at(-1) ?? '');
  return object ? t('ux.changes.conflict.subject', { object, field }) : field;
}

function shown(conflict: Conflict, side: 'base' | 'draft' | 'current', config: Registry): string {
  if (conflict.presence?.[side]?.known === false) return t('b3.baseUnproven');
  if (conflict.presence?.[side]?.present === false) return t('beta3.5728b7b1e370');
  const value = conflict[side];
  return typeof value === 'number' && conflict.path.endsWith('_s') ? durationText(value) : readable(value, config);
}

function Comparison({ draft }: { draft: Draft }) {
  const navigate = useNavigate();
  const back = () => navigate(draftPage(draft.draft_id));
  const { session, choices, setChoices, error, busy, run, restart } = useContinuation(draft, back);
  const halted = !!session && ['halted', 'cancelled'].includes(session.status);
  const missing = !session || session.status !== 'open' || session.conflicts.some(conflict => !choices[conflict.path]);
  const config = session?.config ?? draft.config;
  // Waiting times are what people change most; for them the question can name the thing.
  const timed = !!session?.conflicts.length && session.conflicts.every(conflict => conflict.path.endsWith('_s') && typeof conflict.draft === 'number');
  const sub = session && !session.conflicts.length ? t('ux.changes.conflict.clear')
    : timed && session!.conflicts.length === 1 ? t('ux.changes.conflict.subTime', { field: fieldLabel(session!.conflicts[0]!.path.split('/').at(-1) ?? '') })
      : t('ux.changes.conflict.sub');
  return <>
    <BackLink to={draftPage(draft.draft_id)}>{draftLabel(draft)}</BackLink>
    <PageHead title={t(timed ? 'ux.changes.conflict.titleTime' : 'ux.changes.conflict.title')} sub={sub} />
    {error && <Notice tone="bad" className="mb-4">{error}</Notice>}
    {halted && <Notice tone="warn" className="mb-4">{t('ux.changes.conflict.halted')}</Notice>}
    <Grid>
      <Stack>
        {!session && !error && <Card><Spinner /></Card>}
        {session?.conflicts.map(conflict => <Rows key={conflict.path} aria-label={subject(conflict, config)}>
          {session.conflicts.length > 1 && <Row title={subject(conflict, config)} />}
          <Row title={t('ux.changes.conflict.then')} sub={shown(conflict, 'base', config)} />
          <Row title={t('ux.changes.conflict.mine')} sub={shown(conflict, 'draft', config)} />
          <Row title={t('ux.changes.conflict.now')} sub={shown(conflict, 'current', config)} />
        </Rows>)}
        {session && !session.conflicts.length && <Card><p>{t('ux.changes.conflict.clearHelp')}</p></Card>}
      </Stack>
      <Stack>
        <Card>
          {session?.conflicts.map(conflict => <Field key={conflict.path} label={session.conflicts.length > 1 ? t('ux.changes.conflict.keepWhich', { name: subject(conflict, config) }) : t('ux.changes.conflict.keep')}>{props =>
            <Select {...props} value={choices[conflict.path] ?? ''} onChange={event => setChoices({ ...choices, [conflict.path]: event.target.value })}>
              <option value="">{t('ux.changes.conflict.choose')}</option>
              <option value="draft">{t(timed ? 'ux.changes.conflict.keepMineTime' : 'ux.changes.conflict.keepMine', { value: shown(conflict, 'draft', config) })}</option>
              <option value="current">{t('ux.changes.conflict.keepNow', { value: shown(conflict, 'current', config) })}</option>
            </Select>}</Field>)}
          <Actions>
            <Button disabled={busy} onClick={back}>{t('ux.changes.conflict.later')}</Button>
            <Button disabled={busy} onClick={() => void restart()}>{t('ux.changes.conflict.again')}</Button>
            {!halted && <Button variant="primary" disabled={busy || missing} disabledReason={t('ux.changes.conflict.chooseFirst')} onClick={() => void run()}>{t(session?.conflicts.length ? 'ux.changes.conflict.check' : 'ux.changes.conflict.apply')}</Button>}
          </Actions>
          <TextLink to={`${draftPage(draft.draft_id)}/all?continue=1`}>{t('ux.changes.all')}</TextLink>
        </Card>
      </Stack>
    </Grid>
  </>;
}

export default function ConflictPage() {
  const { draftId = '' } = useParams();
  const { server } = useOpenDraft(draftId);
  if (server.isError) return <><BackLink to="/changes/drafts">{t('ux.changes.back.drafts')}</BackLink><PageHead title={t('ux.changes.draft.gone')} sub={t('ux.changes.draft.goneSub')} /></>;
  return server.data ? <Comparison draft={server.data} /> : <PageLoading title={t('alpha7.nav.drafts')} description={t('ux.changes.intro')} />;
}
