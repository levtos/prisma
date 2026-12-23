import { Plus } from 'lucide-react';
import { useState } from 'react';
import { Grid, PageHead, Row, Rows, SearchField, Section, TextLink } from '@/components/ui/blocks';
import { Spinner } from '@/components/ui/layout';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { t } from '@/i18n';
import { useCapabilities } from '@/lib/queries';
import { templateLine, templateList, templatePath } from './templates';

/** All templates on one page: what Prisma brings along and what is yours. */
export default function TemplatesHome() {
  const src = useAuthoringSource(true);
  const caps = useCapabilities();
  const [query, setQuery] = useState('');
  const needle = query.trim().toLocaleLowerCase('de');
  const all = templateList(src, caps.data);
  const hits = all.filter(entry => `${entry.name} ${templateLine(entry)}`.toLocaleLowerCase('de').includes(needle));
  const column = (shipped: boolean) => hits.filter(entry => entry.shipped === shipped)
    .map(entry => <Row key={entry.typeId} title={entry.name} sub={templateLine(entry)} to={templatePath(entry.typeId, entry.version)} />);
  return <>
    <PageHead title={t('alpha7.nav.templates')} sub={t('ux.tpl.sub')} />
    <SearchField label={t('ux.tpl.search')} value={query} onChange={event => setQuery(event.target.value)} className="mb-4" />
    {src.loading || caps.isPending ? <Spinner /> : <Grid>
      <Section title={t('ux.tpl.broughtAlong')}>
        <Rows>{column(true).length ? column(true) : <Row title={t('ux.tpl.noHit')} />}</Rows>
      </Section>
      <Section title={t('ux.tpl.yours')}>
        <Rows>
          {column(false)}
          {needle && !column(false).length ? <Row title={t('ux.tpl.noHit')} /> : null}
          <Row icon={Plus} title={t('ux.tpl.new')} to="/templates/all?new=1" />
        </Rows>
      </Section>
    </Grid>}
    <div className="ux-actions mt-4 gap-x-5">
      <TextLink to="/templates/all">{t('ux.tpl.manage')}</TextLink>
      <TextLink to="/templates/built-in">{t('alpha7.nav.builtinTemplates')}</TextLink>
    </div>
  </>;
}
