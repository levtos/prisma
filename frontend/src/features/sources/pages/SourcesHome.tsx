import { CircleHelp, Link2, Cable } from 'lucide-react';
import { useSearchParams } from 'react-router';
import { Card, Grid, Row, Rows, SearchField, Section, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Spinner } from '@/components/ui/layout';
import { ReadOnlyNotice } from '@/features/authoring/DraftBar';
import { sourceHref } from '@/features/authoring/ObjectReadLinks';
import { isObject } from '@/lib/json';
import { asArray, asObject } from '@/features/authoring/model';
import { useRouteFilters } from '@/lib/route-filters';
import { t } from '@/i18n';
import type { SourceItem } from './model';
import { SourcesHead } from './SourcesHead';
import { useSources } from './useSources';

/** "Woher kommen die Antworten?" – what needs a person first, then what answers. */
export default function SourcesHome({ add }: { add?: 'calendar' }) {
  const { config, loading, items } = useSources();
  const [search, setSearch] = useRouteFilters().field('q', '');
  const [params, setParams] = useSearchParams();
  const template = params.get('freshness');
  const wanted = params.getAll('source_id');
  const rows = asArray(config?.sources).filter(isObject);
  const inFilter = (item: SourceItem) => {
    if (wanted.length) return wanted.includes(item.id);
    if (!template) return true;
    const selection = asObject(rows.find(row => row.source_id === item.id)?.freshness_selection);
    return selection.template_id === template || selection.comparison_template_id === template;
  };
  const needle = search.trim().toLocaleLowerCase('de');
  const shown = items.filter(item => inFilter(item) && (!needle || `${item.name} ${item.room ?? ''} ${item.kind}`.toLocaleLowerCase('de').includes(needle)));
  const urgent = shown.filter(item => item.problem);
  const open = shown.filter(item => item.openKind);
  const answering = shown.filter(item => !item.problem);
  const row = (item: SourceItem) => <Row key={item.id} icon={item.icon} title={item.name} sub={item.line} to={sourceHref(item.id)} />;
  return <>
    <SourcesHead current="devices" add={add} />
    <ReadOnlyNotice what={t('features.sources.SourcesPage.sources_bindings_613cff')} />
    <SearchField label={t('ux.sources.search')} value={search} onChange={event => setSearch(event.target.value)} />
    {(template || wanted.length > 0) && <p className="mt-3"><Button onClick={() => { const next = new URLSearchParams(params); next.delete('freshness'); next.delete('source_id'); setParams(next); }}>{t('b4.clearFilter')}</Button></p>}
    {loading && <Spinner />}
    {!loading && !items.length && <Card className="mt-5"><p>{t('ux.sources.none')}</p></Card>}
    {!loading && items.length > 0 && !shown.length && <p className="ux-small mt-5">{t('ux.sources.noMatch')}</p>}
    <Grid className="mt-6">
      {(urgent.length > 0 || open.length > 0) && <Section title={t('ux.sources.needsYou')}>
        <Rows>
          {urgent.map(row)}
          {open.length > 0 && <Row icon={CircleHelp} title={t('ux.sources.kind.open')} sub={t(open.length === 1 ? 'ux.sources.openOne' : 'ux.sources.openMany', { count: open.length })} to="/sources/freshness/kind" />}
        </Rows>
      </Section>}
      {!loading && <Section title={t('ux.sources.answering')}>
        <Rows>
          {answering.map(row)}
          <Row icon={Link2} title={t('ux.sources.links')} sub={t('ux.sources.links.sub')} to="/sources/bindings" />
          <Row icon={Cable} title={t('ux.sources.needs')} sub={t('ux.sources.needs.row')} to="/sources/dependencies" />
        </Rows>
      </Section>}
    </Grid>
    {/* The former list with every setting stays one step away. */}
    <p className="mt-4"><TextLink to="/sources/technical">{t('ux.sources.allSettings')}</TextLink></p>
  </>;
}
