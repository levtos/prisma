import { Cable, Calculator, Clock, FileUp, History, PencilLine, Play, Plus, ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import { ButtonLink, Card, Grid, PageHead, Row, Rows, SearchField, Section, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { FileImport } from './FileImport';
import { refusalText, useOverview } from './server';
import { catalog, draftPath, filePath, searched, type Entry } from './tools';

export const contractCount = (count: number) => t(count === 1 ? 'ux.tools.contractsOne' : 'ux.tools.contracts', { count });

export default function ToolsPage() {
  const overview = useOverview();
  const [words, setWords] = useState('');
  if (overview.isError) return <Notice tone="bad">{refusalText(overview.error)}</Notice>;
  if (!overview.data) return <Spinner />;
  const all = catalog(overview.data);
  const found = { blueprints: searched(all.blueprints, words), tools: searched(all.tools, words), examples: searched(all.examples, words) };
  const drafts = overview.data.drafts;
  const row = (entry: Entry, icon: typeof Clock, sub: string, value?: string) =>
    <Row key={entry.id} icon={icon} title={entry.name} sub={sub} value={value} to={filePath(entry.target)} />;

  return <>
    <PageHead title={t('ux.tools.title')} sub={t('ux.tools.intro')} action={<ButtonLink primary icon={Plus} to="/tools/new">{t('ux.tools.new.title')}</ButtonLink>} />
    <FileImport>{(choose, busy) => <div className="mb-4 flex gap-2">
      <SearchField className="min-w-0 flex-1" label={t('ux.tools.search')} value={words} onChange={event => setWords(event.target.value)} />
      <Button disabled={busy} onClick={choose}><FileUp size={18} strokeWidth={1.75} aria-hidden="true" />{t('ux.tools.file.choose')}</Button>
    </div>}</FileImport>
    <Grid>
      <Stack>
        <Section title={t('ux.tools.blueprints')}>
          {found.blueprints.length ? <Rows>{found.blueprints.map(entry => row(entry, Clock, entry.description, contractCount(entry.uses)))}</Rows>
            : <Card><p>{t(words ? 'ux.tools.noMatch' : 'ux.tools.noBlueprints')}</p></Card>}
        </Section>
        {drafts.length > 0 && <Section title={t('ux.tools.drafts')}>
          <Rows>{drafts.map(draft => <Row key={draft.draft_id} icon={PencilLine} title={draft.name || t('ux.decide.unnamed')} sub={t('ux.tools.draftSub')} to={draftPath(draft.draft_id)} />)}</Rows>
        </Section>}
      </Stack>
      <Stack>
        <Rows>
          <Row icon={Cable} title={t('ux.tools.usable.title')} sub={t('ux.tools.usable.row')} to="/tools/usable" />
          <Row icon={History} title={t('ux.ai.own.title')} sub={t('ux.ai.own.sub')} to="/tools/changes" />
          <Row icon={ShieldCheck} title={t('ux.tools.limits.title')} sub={t('ux.tools.limits.row')} to="/tools/limits" />
        </Rows>
        {found.tools.length > 0 && <Section title={t('ux.tools.helpers')}>
          <Rows>{found.tools.map(entry => row(entry, Calculator, entry.uses ? t('ux.tools.usedBy', { text: entry.description, contracts: contractCount(entry.uses) }) : entry.description))}</Rows>
        </Section>}
        {found.examples.length > 0 && <Section title={t('ux.tools.examples')}>
          <Rows>{found.examples.map(entry => row(entry, Play, entry.example ?? entry.description))}</Rows>
        </Section>}
      </Stack>
    </Grid>
  </>;
}
