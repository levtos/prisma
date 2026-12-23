import { useMemo } from 'react';
import { useParams, useSearchParams } from 'react-router';
import { useQuery } from '@tanstack/react-query';
import { Check } from 'lucide-react';
import { Actions, BackLink, ButtonLink, Card, Grid, Hero, PageHead, Row, Rows, Stack, TextLink } from '@/components/ui/blocks';
import { Spinner } from '@/components/ui/layout';
import { typeCatalog } from '@/features/authoring/catalog';
import { contractTitle } from '@/features/contracts/presentation';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { useActiveRevision, useCapabilities, useRevisions } from '@/lib/queries';
import { contractsOf, editions, withContract } from './history';
import { extensions, type Library } from './library';
import { objectPage } from './VersionsHome';
import { changeLines, stateTime } from './words';

export type Kind = 'tool' | 'blueprint' | 'contract';
export interface Edited { number: number; title: string; current: boolean; differs: string; users: string[] }
export interface History { pending: boolean; error: string; name: string; rows: Edited[] }

export const targetOf = (kind: 'tool' | 'blueprint', id: string, version: number) => `${kind === 'tool' ? 'tool:' : ''}${id}@${version}`;

function useContractHistory(id: string, enabled: boolean): History {
  const revisions = useRevisions();
  const active = useActiveRevision();
  const caps = useCapabilities();
  return useMemo(() => {
    const config = active.data?.config;
    const now = contractsOf(config).find(row => row.contract_id === id);
    const list = enabled ? editions(revisions.data ?? [], id) : [];
    const current = [...list].reverse().find(item => now && JSON.stringify(item.row) === JSON.stringify(now));
    const types = typeCatalog(caps.data, config);
    const rows = [...list].reverse().map(item => ({
      number: item.number, title: stateTime(item.since.created_at, Date.now()), current: item === current, users: [id],
      differs: config && item !== current ? changeLines(config, withContract(config, item.row), types).map(line => line.sub).join(' · ') : '',
    }));
    return { pending: revisions.isPending || active.isPending, error: revisions.isError ? describeError(revisions.error) : '', name: contractTitle(now ?? list.at(-1)?.row, id), rows };
  }, [id, enabled, revisions.data, revisions.isPending, revisions.isError, revisions.error, active.data, active.isPending, caps.data]);
}

function useExtensionHistory(kind: 'tool' | 'blueprint', id: string, enabled: boolean): History {
  const library = useQuery({ queryKey: ['extensions', 'library'], queryFn: () => extensions<Library>('list'), enabled });
  const versions = (library.data?.versions ?? []).filter(row => row.id === id && (row.kind ?? 'blueprint') === kind).sort((a, b) => b.version - a.version);
  const uses = useQuery({
    queryKey: ['extensions', 'uses', kind, id, versions.map(row => row.version)], enabled: enabled && versions.length > 0,
    queryFn: () => Promise.all(versions.map(row => extensions<{ contracts: string[] }>('uses', { target: targetOf(kind, id, row.version) }))),
  });
  const active = useActiveRevision();
  const contracts = contractsOf(active.data?.config);
  const rows = versions.map((row, index) => {
    const users = (uses.data?.[index]?.contracts ?? []).map(user => contractTitle(contracts.find(item => item.contract_id === user), user));
    return { number: row.version, title: t('ux.changes.versions.edition', { number: row.version }), current: users.length > 0, differs: '', users };
  });
  return { pending: library.isPending || versions.length > 0 && uses.isPending, error: library.isError ? describeError(library.error) : uses.isError ? describeError(uses.error) : '', name: versions[0]?.name ?? id, rows };
}

export function useHistoryOf(kind: Kind, id: string): History {
  const contract = useContractHistory(id, kind === 'contract');
  const extension = useExtensionHistory(kind === 'tool' ? 'tool' : 'blueprint', id, kind !== 'contract');
  return kind === 'contract' ? contract : extension;
}

export default function ObjectVersions() {
  const { kind: asked = '', id = '' } = useParams();
  const kind: Kind = asked === 'tool' || asked === 'blueprint' ? asked : 'contract';
  const [params, setParams] = useSearchParams();
  const history = useHistoryOf(kind, id);
  const chosen = history.rows.find(row => row.number === Number(params.get('fassung'))) ?? history.rows.find(row => !row.current);
  const back = <BackLink to={`/changes/versions?art=${kind}`}>{t('ux.changes.back.versions')}</BackLink>;
  const title = t('ux.changes.versions.of', { kind: t(`ux.changes.art.${kind}`) });
  if (history.pending) return <>{back}<PageHead title={title} /><Card><Spinner /></Card></>;
  if (history.error || !history.rows.length) return <>{back}<PageHead title={title} sub={history.error || t('ux.changes.versions.gone')} /></>;
  return <>
    {back}
    <PageHead title={title} sub={history.name} />
    <Grid>
      <Stack>
        <Rows>{history.rows.map(row => {
          const selected = row.number === chosen?.number;
          // Contracts are named by their moment; the server stores none for tools and blueprints.
          const note = kind === 'contract'
            ? row.current ? 'ux.changes.versions.editionApplies' : selected ? 'ux.changes.versions.editionChosen' : 'ux.changes.versions.edition'
            : row.current ? 'ux.changes.versions.appliesNow' : selected ? 'ux.changes.versions.chosen' : 'ux.changes.versions.earlier';
          return <Row key={row.number} title={row.title}
            sub={t(note, { number: row.number })} selected={selected} onClick={row.current ? undefined : () => setParams({ fassung: String(row.number) }, { replace: true })}
            value={selected ? <Check size={16} aria-hidden="true" /> : undefined} />;
        })}</Rows>
        {kind === 'contract' && <div><TextLink to={`/contracts/view/${encodeURIComponent(id)}?view=history`}>{t('ux.changes.versions.answers')}</TextLink></div>}
      </Stack>
      <Stack>
        {chosen ? <Card>
          <Hero as="h2" sub={chosen.differs ? t('ux.changes.versions.differs', { text: chosen.differs }) : chosen.users.length && kind !== 'contract' ? t('ux.changes.versions.usedBy', { names: chosen.users.join(', ') }) : t('ux.changes.versions.unused')}>{t('ux.changes.versions.edition', { number: chosen.number })}</Hero>
          <Actions><ButtonLink primary to={`${objectPage(kind, id)}/switch?fassung=${chosen.number}`}>{t('ux.changes.versions.switch')}</ButtonLink></Actions>
        </Card> : <Card><p>{t('ux.changes.versions.onlyOne')}</p></Card>}
      </Stack>
    </Grid>
  </>;
}
