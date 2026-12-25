import { useInfiniteQuery, useQueryClient } from '@tanstack/react-query';
import { History } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router';
import { BackLink, Card, Grid, Hero, PageHead, Row, Rows, Section, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/dialog';
import { Notice, Spinner } from '@/components/ui/layout';
import { extensions } from '@/features/changes/library';
import { t } from '@/i18n';
import { uuid } from '@/lib/uuid';
import { whenLabel, whenText } from '@/lib/when';
import { gapLines, protectionLines } from './EffectsView';
import { accessName, refusalText, valueText, type Budget, type Plan } from './server';

interface Value { label: string; unit: string | null; before: unknown; after: unknown }
/** What the two stored versions say; `parts` are the changes a single number cannot show. */
interface Difference { values?: Value[]; parts?: string[]; missing?: boolean }
interface Switched { id: string; name: string | null; before: number | null; after: number | null; difference?: Difference | null }
interface Activation {
  request_id: string; at: string; ai: boolean; by: string; prepared_by: string; reason: string;
  name: string; version: number; contracts: Switched[]; undo: 'done' | 'none' | 'possible' | 'newer';
}
interface Page { items: Activation[]; next_offset: number | null; budget: Budget }

const useActivity = () => useInfiniteQuery({
  queryKey: ['extensions', 'activity'], retry: false, initialPageParam: 0,
  queryFn: ({ pageParam }) => extensions<Page>('activity', { offset: pageParam }),
  getNextPageParam: page => page.next_offset ?? undefined,
});

const NAMED = 3;
/** Up to three names; of a larger change the first one and how many more. */
const names = (row: Activation) => {
  const all = row.contracts.map(contract => contract.name ?? t('ux.decide.newContract'));
  return all.length > NAMED ? t('ux.ai.namesMore', { name: all[0]!, count: all.length - 1 }) : all.join(', ') || row.name;
};
const step = (contract: Switched) => contract.before === null ? t('ux.ai.step.added', { after: contract.after ?? 0 })
  : contract.after === null ? t('ux.ai.step.removed') : t('ux.ai.step.changed', { before: contract.before, after: contract.after });
const titled = (contract: Switched) => contract.name ?? t('ux.decide.newContract');
/** A few values and nothing else: then the old and new number say it all. */
const plain = (difference: Difference | null | undefined) => !!difference?.values?.length && difference.values.length <= 3 && !difference.parts?.length;
const change = (value: Value) => t('ux.ai.value', { before: valueText(value.before), after: valueText(value.after, value.unit) });

/** Big answer per contract: "10 → 15 Minuten", else the two versions and the way to compare them. */
function Heroes({ row, base }: { row: Activation; base: string }) {
  return <>
    {row.contracts.map(contract => plain(contract.difference)
      ? contract.difference!.values!.map(value => <Hero key={`${contract.id}:${value.label}`} as="h2" sub={t('ux.ai.valueOf', { name: titled(contract), label: value.label })}>{change(value)}</Hero>)
      : <Hero key={contract.id} as="h2" sub={titled(contract)}>{step(contract)}</Hero>)}
    {row.contracts.some(contract => contract.difference?.missing) && <p className="text-warn">{t('ux.ai.missing')}</p>}
    {row.contracts.some(contract => contract.difference && !contract.difference.missing && !plain(contract.difference))
      && <div><TextLink to={`${base}/${row.request_id}/compare`}>{t('ux.ai.compare')}</TextLink></div>}
  </>;
}

function Compare({ row, base }: { row: Activation; base: string }) {
  return <>
    <BackLink to={`${base}/${row.request_id}`}>{by(row)}</BackLink>
    <PageHead title={t('ux.ai.compare')} sub={t('ux.ai.blueprint', { name: row.name, version: row.version })} />
    <div className="ux-stack max-w-[640px]">
      {row.contracts.map(contract => <Section key={contract.id} title={titled(contract)}>
        <p className="mb-2.5">{step(contract)}</p>
        {contract.difference?.missing ? <p className="text-warn">{t('ux.ai.missing')}</p> : <Rows>
          {contract.difference?.values?.map(value => <Row key={value.label} title={value.label} sub={change(value)} />)}
          {contract.difference?.parts?.map(part => <Row key={part} title={t(`ux.ai.part.${part}`)} />)}
          {!contract.difference?.values?.length && !contract.difference?.parts?.length && <Row title={t('ux.ai.same')} />}
        </Rows>}
      </Section>)}
    </div>
  </>;
}

function Undo({ row }: { row: Activation }) {
  const client = useQueryClient();
  const [plan, setPlan] = useState<Plan>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);
  const request = useRef(uuid());
  const run = async (fn: () => Promise<void>) => {
    setBusy(true); setError('');
    try { await fn(); } catch (failure) { setPlan(undefined); setError(refusalText(failure)); }
    finally { setBusy(false); }
  };
  const look = () => run(async () => { request.current = uuid(); setPlan(await extensions<Plan>('preview', { receipt: row.request_id })); });
  const undo = () => run(async () => {
    await extensions('rollback', { plan_id: plan!.plan_id, plan_digest: plan!.plan_digest, request_id: request.current });
    setPlan(undefined); setDone(true); await client.invalidateQueries();
  });
  if (done) return <p role="status" className="text-ok">{t('ux.ai.undone')}</p>;
  if (row.undo !== 'possible') return <p className="ux-small">{t(`ux.ai.undo.${row.undo}`)}</p>;
  return <>
    {error && <Notice tone="bad">{error}</Notice>}
    <p className="ux-small">{t('ux.ai.readers')}</p>
    <div><Button variant="primary" disabled={busy} onClick={() => void look()}>{t('ux.ai.undo.action')}</Button></div>
    <ConfirmDialog open={!!plan} onOpenChange={open => !open && setPlan(undefined)} title={t('ux.ai.undo.title')} description={t('ux.ai.undo.help')} confirmLabel={t('ux.ai.undo.confirm')} busy={busy} onConfirm={() => void undo()}>
      {plan && <div className="space-y-2">
        <p>{row.contracts.map(contract => t('ux.ai.undo.line', { name: contract.name ?? t('ux.decide.newContract'), step: contract.before === null ? t('ux.ai.step.removed') : step({ ...contract, before: contract.after, after: contract.before }) })).join(' ')}</p>
        {[...gapLines(plan), ...protectionLines(plan)].map(line => <p key={line} className="text-warn">{line}</p>)}
      </div>}
    </ConfirmDialog>
  </>;
}

const by = (row: Activation) => row.ai ? t('ux.ai.by', { access: accessName(row.by) }) : t('ux.ai.own.by');

/** Finished switches with their way back: those of the AI, or with `own` those you made yourself. */
export default function AiPage({ own = false }: { own?: boolean }) {
  const base = own ? '/tools/changes' : '/changes/ai';
  const title = t(own ? 'ux.ai.own.title' : 'ux.ai.title');
  const { requestId, part } = useParams();
  const activity = useActivity();
  const rows = activity.data?.pages.flatMap(page => page.items) ?? [];
  const found = rows.find(row => row.request_id === requestId);
  const budget = activity.data?.pages[0]?.budget;
  // A linked entry may lie behind the first page.
  useEffect(() => { if (requestId && !found && activity.hasNextPage && !activity.isFetching) void activity.fetchNextPage(); }, [requestId, found, activity]);
  if (activity.isError) return <Notice tone="bad">{refusalText(activity.error)}</Notice>;
  if (!activity.data) return <Spinner />;

  if (requestId) {
    if (!found) return <>
      <BackLink to={base}>{title}</BackLink>
      {activity.hasNextPage ? <Spinner /> : <Card><p>{t('ux.ai.gone')}</p></Card>}
    </>;
    if (part === 'compare') return <Compare row={found} base={base} />;
    return <>
      <BackLink to={base}>{title}</BackLink>
      <PageHead title={by(found)} sub={t('ux.ai.taken', { when: whenText(found.at, Date.now()) })} />
      <Grid>
        <Stack>
          <Card>
            <Heroes row={found} base={base} />
            <p>{t('ux.ai.blueprint', { name: found.name, version: found.version })}</p>
            {found.reason && <p className="ux-small">{t('ux.decide.reason', { reason: found.reason })}</p>}
            <Undo key={found.request_id} row={found} />
          </Card>
        </Stack>
        <Stack>
          <Rows>
            {found.contracts.filter(contract => contract.after !== null).map(contract => <Row key={contract.id} title={titled(contract)} to={`/contracts/view/${encodeURIComponent(contract.id)}`} />)}
            {found.ai && <Row title={t('ux.ai.brake')} to={`/settings/keys/${found.by}`} />}
          </Rows>
        </Stack>
      </Grid>
    </>;
  }

  const shown = rows.filter(row => row.ai !== own);
  return <>
    {own ? <BackLink to="/tools">{t('ux.tools.title')}</BackLink> : <BackLink to="/changes/drafts">{t('ux.decide.backChanges')}</BackLink>}
    <PageHead title={title} sub={t(own ? 'ux.ai.own.intro' : 'ux.ai.intro')} />
    <Grid>
      <Stack>
        {shown.length ? <Rows>{shown.map(row => <Row key={row.request_id} icon={History} title={own ? names(row) : t('ux.ai.row', { time: whenLabel(row.at, Date.now()), access: accessName(row.by) })}
          sub={own ? t('ux.ai.own.row', { time: whenLabel(row.at, Date.now()), name: row.name, version: row.version }) : row.reason ? t('ux.ai.rowSub', { names: names(row), reason: row.reason }) : names(row)} to={`${base}/${row.request_id}`} />)}</Rows>
          : <Card><p>{t(own ? 'ux.ai.own.none' : activity.hasNextPage ? 'ux.ai.noneYet' : 'ux.ai.none')}</p></Card>}
        {activity.hasNextPage && <div><Button disabled={activity.isFetching} onClick={() => void activity.fetchNextPage()}>{t('ux.ai.older')}</Button></div>}
      </Stack>
      <Stack>
        {budget && !own && <Card>
          <Hero as="h2" sub={t('ux.ai.limit', { limit: budget.limit })}>{t(budget.used === 1 ? 'ux.ai.usedOne' : 'ux.ai.used', { count: budget.used })}</Hero>
          <div><TextLink to="/settings/keys">{t('ux.ai.access')}</TextLink></div>
        </Card>}
      </Stack>
    </Grid>
  </>;
}
