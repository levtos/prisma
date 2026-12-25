import { useMemo, useState } from 'react';
import { Navigate, useLocation, useNavigate, useSearchParams } from 'react-router';
import { useQuery } from '@tanstack/react-query';
import { Actions, Card, Grid, Pill, Row, Rows, Stack, TextButton, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, Select } from '@/components/ui/form';
import { Spinner } from '@/components/ui/layout';
import { typeCatalog } from '@/features/authoring/catalog';
import { str } from '@/features/authoring/model';
import { contractTitle } from '@/features/contracts/presentation';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { useActiveRevision, useCapabilities, useRevisions } from '@/lib/queries';
import { ChangesHead } from './ChangesHead';
import { extensions, NONE_KEY, type Library } from './library';
import { contractsOf, editions } from './history';
import { authorText, stateSummary, stateTime } from './words';

type Art = 'states' | 'tool' | 'blueprint' | 'contract';
const STATES_SHOWN = 20;
const ARTS: Art[] = ['states', 'tool', 'blueprint', 'contract'];
export const objectPage = (kind: Exclude<Art, 'states'>, id: string) => `/changes/versions/${kind}/${encodeURIComponent(id)}`;

function States() {
  const revisions = useRevisions();
  const active = useActiveRevision();
  const caps = useCapabilities();
  const navigate = useNavigate();
  const [first, setFirst] = useState<number>();
  const [second, setSecond] = useState<number>();
  const rows = useMemo(() => {
    const sorted = [...revisions.data ?? []].sort((a, b) => b.revision - a.revision);
    const types = typeCatalog(caps.data, sorted[0]?.config);
    return sorted.map((row, index) => {
      return { ...row, summary: t('ux.changes.by', { summary: stateSummary(row, sorted[index + 1], types), who: authorText(row.actor) }) };
    });
  }, [revisions.data, caps.data]);
  const [shown, setShown] = useState(STATES_SHOWN);
  if (revisions.isPending) return <Card><Spinner /></Card>;
  if (revisions.isError) return <Card role="alert"><p>{describeError(revisions.error)}</p></Card>;
  if (!rows.length) return <Card><p>{t('ux.changes.drafts.noStateHelp')}</p></Card>;
  const now = Date.now();
  const a = first ?? rows[1]?.revision ?? rows[0]!.revision; const b = second ?? rows[0]!.revision;
  const choose = (label: string, value: number, set: (next: number) => void) => <Field label={label}>{props =>
    <Select {...props} value={value} onChange={event => set(Number(event.target.value))}>
      {rows.map(row => <option key={row.revision} value={row.revision}>{stateTime(row.created_at, now)}</option>)}
    </Select>}</Field>;
  return <Grid>
    <Stack>
      <Card>
        {choose(t('ux.changes.versions.first'), a, setFirst)}
        {choose(t('ux.changes.versions.second'), b, setSecond)}
        <div><Button variant="primary" disabled={rows.length < 2 || a === b} disabledReason={t(rows.length < 2 ? 'alpha9.versions.needTwo' : 'ux.changes.versions.sameTwo')}
          onClick={() => navigate(`/changes/versions/compare?a=${Math.min(a, b)}&b=${Math.max(a, b)}`)}>{t('ux.changes.versions.compare')}</Button></div>
      </Card>
    </Stack>
    <Stack>
      <Rows>{rows.slice(0, shown).map(row => <Row key={row.revision} title={stateTime(row.created_at, now)} to={`/changes/all/versions?revision=${row.revision}`}
        sub={row.revision === active.data?.revision ? t('ux.changes.versions.applies', { summary: row.summary }) : row.summary} />)}</Rows>
      <Actions className="gap-x-5">{rows.length > shown && <TextButton onClick={() => setShown(shown + STATES_SHOWN)}>{t('ux.ai.older')}</TextButton>}<TextLink to="/changes/all/versions">{t('ux.changes.all')}</TextLink></Actions>
    </Stack>
  </Grid>;
}

function Extensions({ kind }: { kind: 'tool' | 'blueprint' }) {
  const library = useQuery({ queryKey: ['extensions', 'library'], queryFn: () => extensions<Library>('list') });
  if (library.isPending) return <Card><Spinner /></Card>;
  if (library.isError) return <Card role="alert"><p>{describeError(library.error)}</p></Card>;
  const groups = new Map<string, { name: string; count: number }>();
  for (const version of library.data.versions) {
    if ((version.kind ?? 'blueprint') !== kind) continue;
    groups.set(version.id, { name: version.name, count: (groups.get(version.id)?.count ?? 0) + 1 });
  }
  return <Grid><Stack>
    {groups.size ? <Rows>{[...groups].map(([id, group]) => <Row key={id} title={group.name} sub={t(group.count === 1 ? 'ux.changes.versions.one' : 'ux.changes.versions.many', { count: group.count })} to={objectPage(kind, id)} />)}</Rows>
      : <Card><p>{t(NONE_KEY[kind])}</p></Card>}
  </Stack></Grid>;
}

function Contracts() {
  const revisions = useRevisions();
  const active = useActiveRevision();
  if (revisions.isPending || active.isPending) return <Card><Spinner /></Card>;
  const contracts = contractsOf(active.data?.config);
  return <Grid><Stack>
    {contracts.length ? <Rows>{contracts.map(row => {
      const id = str(row.contract_id); const count = editions(revisions.data ?? [], id).length;
      return <Row key={id} title={contractTitle(row, id)} sub={t(count === 1 ? 'ux.changes.versions.one' : 'ux.changes.versions.many', { count })} to={objectPage('contract', id)} />;
    })}</Rows> : <Card><p>{t('ux.changes.versions.noContracts')}</p></Card>}
  </Stack></Grid>;
}

export default function VersionsHome() {
  const [params, setParams] = useSearchParams();
  const search = useLocation().search;
  // Older links name a stored state in the address; the page that shows it is the full one.
  if (params.has('revision')) return <Navigate to={`/changes/all/versions${search}`} replace />;
  const art = ARTS.find(item => item === params.get('art')) ?? 'states';
  return <>
    <ChangesHead current="versions" />
    <div className="ux-actions mb-4" role="group" aria-label={t('ux.changes.versions.kinds')}>
      {ARTS.map(item => <Pill key={item} pressed={item === art} onClick={() => setParams(item === 'states' ? {} : { art: item }, { replace: true })}>{t(`ux.changes.art.${item}`)}</Pill>)}
    </div>
    {art === 'states' ? <States /> : art === 'contract' ? <Contracts /> : <Extensions key={art} kind={art} />}
  </>;
}
