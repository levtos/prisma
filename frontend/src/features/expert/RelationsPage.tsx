import { Cable, FileCode2 } from 'lucide-react';
import { useState } from 'react';
import { Navigate, useLocation, useSearchParams } from 'react-router';
import { Actions, PageHead, Pill, Row, Rows, TextLink } from '@/components/ui/blocks';
import { Field, Select } from '@/components/ui/form';
import { Spinner } from '@/components/ui/layout';
import { contractHref, sourceHref } from '@/features/authoring/ObjectReadLinks';
import { useWorkingDocument } from '@/features/authoring/WorkingDocument';
import { buildGraph, dependencyChain, reach, type Graph, type GraphNode } from '@/features/graph/buildGraph';
import { t } from '@/i18n';
import { useActiveExport } from '@/lib/queries';
import { useRouteFilters } from '@/lib/route-filters';
import { joinWords } from './templates';

/** What a node reads directly; a derived result stands for the contract that produces it. */
function needs(graph: Graph, id: string): GraphNode[] {
  return graph.edges.filter(edge => edge.target === id).flatMap(edge => {
    const node = graph.nodes.find(item => item.id === edge.source)!;
    return node.kind === 'result' ? needs(graph, node.id) : [node];
  });
}

/** The chain of one start, from where the report comes in to the last contract that uses it. */
export default function RelationsPage() {
  const [params] = useSearchParams();
  const { state } = useLocation();
  const route = useRouteFilters();
  const [requested, setStart] = route.field('start', '');
  const active = useActiveExport();
  const doc = useWorkingDocument();
  const [draft, setDraft] = useState(false);
  // Saved links into the picture keep opening the picture.
  if (['node', 'q', 'structural'].some(key => params.has(key))) return <Navigate to={`/contracts/relations/all?${params}`} state={state} replace />;
  const hasDraft = doc.editing && !!doc.config;
  const shown = draft && hasDraft ? doc.config : active.data;
  const graph = buildGraph(shown);
  const choices = graph.nodes.filter(node => node.kind !== 'result').sort((a, b) => a.label.localeCompare(b.label, 'de'));
  const start = choices.find(node => node.id === requested)
    ?? choices.find(node => node.kind === 'source' && reach(graph, node.id).downstream.length)
    ?? choices[0];
  const chain = dependencyChain(graph, start?.id ?? null);
  const depth = (id: string) => reach(chain, id).upstream.length;
  const rows = chain.nodes.filter(node => node.kind !== 'result').sort((a, b) => depth(a.id) - depth(b.id) || a.label.localeCompare(b.label, 'de'));
  const line = (node: GraphNode) => {
    if (node.kind === 'source') return t('ux.rel.source');
    const names = [...new Set(needs(chain, node.id).map(item => item.label))];
    return names.length ? t('ux.rel.needs', { names: joinWords(names).replace(` ${t('ux.rel.orWord')} `, ` ${t('ux.rel.andWord')} `) }) : t('ux.rel.free');
  };

  return <>
    <PageHead title={t('ux.rel.title')} sub={t('ux.rel.sub')} />
    <Actions className="mb-4">
      <Pill pressed={!draft || !hasDraft} onClick={() => setDraft(false)}>{t('ux.rel.valid')}</Pill>
      {hasDraft && <Pill pressed={draft} onClick={() => setDraft(true)}>{t('ux.rel.draft')}</Pill>}
    </Actions>
    {active.isPending ? <Spinner /> : !start ? <Rows><Row title={t('ux.rel.empty')} /></Rows> : <>
      <Field label={t('ux.rel.start')} className="mb-4">{props => <Select {...props} value={start.id} onChange={event => setStart(event.target.value)}>
        {choices.map(node => <option key={node.id} value={node.id}>{t(node.kind === 'source' ? 'ux.rel.optionSource' : 'ux.rel.optionContract', { name: node.label })}</option>)}
      </Select>}</Field>
      <Rows>
        {rows.map((node, index) => <Row key={node.id} icon={node.kind === 'source' ? Cable : FileCode2} title={t('ux.flow.step', { n: index + 1, state: node.label })} sub={line(node)}
          to={node.kind === 'source' ? sourceHref(node.id.slice('source:'.length)) : contractHref(node.contractId!)} />)}
      </Rows>
    </>}
    <p className="mt-4"><TextLink to={start ? `/contracts/relations/all?node=${encodeURIComponent(start.id)}` : '/contracts/relations/all'}>{t('ux.rel.picture')}</TextLink></p>
  </>;
}
