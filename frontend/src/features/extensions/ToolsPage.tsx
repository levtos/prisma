import { Cable, FileUp, Folder, FolderPlus, History, PencilLine, Play, Plus, ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import { useSearchParams } from 'react-router';
import { Actions, BackLink, ButtonLink, Card, PageHead, Row, Rows, SearchField, Section, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { FileImport } from './FileImport';
import { refusalText, useOverview } from './server';
import { ToolFolderDialog, type FolderEdit } from './ToolFolderDialog';
import { themeOf, themes, useToolFolders } from './toolFolders';
import { draftPath, familyOf, filePath, searched, shelves, type Entry } from './tools';

const folderPath = (id: string) => `/tools?folder=${encodeURIComponent(id)}`;
const titleOf = (theme: string) => t(`ux.tools.folder.theme.${theme}`);
const countOf = (count: number) => t(count === 1 ? 'ux.tools.folder.oneFile' : 'ux.tools.folder.files', { count });
const PAGE_SIZE = 24;

function FileCards({ entries, onAssign }: { entries: Entry[]; onAssign?: (entry: Entry) => void }) {
  return <div className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
    {entries.map(entry => <Card key={entry.target} className="flex min-w-0 flex-col gap-3 [overflow-wrap:anywhere]">
      <div>
        <p className="ux-small">{t(entry.kind === 'tool' ? 'ux.tools.folder.tool' : 'ux.tools.folder.blueprint')}</p>
        <h3 className="ux-h2"><TextLink to={filePath(entry.target)}>{entry.name}</TextLink></h3>
        <p className="ux-small">{entry.description}</p>
      </div>
      <dl className="text-sm">
        <dt className="font-medium">{t('ux.tools.folder.inputs')}</dt>
        <dd className="mb-1 text-muted">{entry.inputs.join(', ') || t('ux.tools.folder.noPorts')}</dd>
        <dt className="font-medium">{t('ux.tools.folder.outputs')}</dt>
        <dd className="text-muted">{entry.outputs.join(', ') || t('ux.tools.folder.noPorts')}</dd>
      </dl>
      <Actions className="mt-auto">
        <ButtonLink to={filePath(entry.target, 'try')} icon={Play}>{t('ux.tools.folder.try')}</ButtonLink>
        {onAssign && <Button variant="ghost" size="icon" aria-label={t('ux.tools.folder.assignFile', { name: entry.name })} onClick={() => onAssign(entry)}><FolderPlus size={18} aria-hidden="true" /></Button>}
      </Actions>
    </Card>)}
  </div>;
}

export default function ToolsPage() {
  const overview = useOverview();
  const folders = useToolFolders();
  const [params] = useSearchParams();
  const [words, setWords] = useState('');
  const [page, setPage] = useState(0);
  const [edit, setEdit] = useState<FolderEdit>();
  if (overview.isError) return <Stack>
    <Notice tone="bad">{refusalText(overview.error)}</Notice>
    <Actions><Button onClick={() => void overview.refetch()}>{t('ux.tools.folder.retry')}</Button></Actions>
  </Stack>;
  if (!overview.data) return <Spinner />;
  const { own, shipped } = shelves(overview.data);
  const files = [...own, ...shipped];
  const refs = new Map([...shipped, ...own].map(entry => [familyOf(entry), entry]));
  const filesIn = (keys: string[]) => keys.flatMap(key => {
    const file = refs.get(key);
    return file ? [file] : [];
  });
  const selected = params.get('folder');
  const personal = folders.items.find(folder => `own-${folder.id}` === selected);
  const topics = [...Object.keys(themes), 'other'].map(id => ({
    id, entries: shipped.filter(entry => themeOf(familyOf(entry)) === id),
  })).filter(folder => folder.entries.length > 0);
  const topic = topics.find(folder => folder.id === selected);
  const inFolder = personal ? filesIn(personal.files) : topic?.entries;
  const search = words.trim().length > 0;
  const found = searched(inFolder ?? files, words);
  const pages = Math.ceil(found.length / PAGE_SIZE);
  const currentPage = Math.min(page, Math.max(0, pages - 1));
  const assign = folders.ready && folders.items.length
    ? (entry: Entry) => setEdit({ file: familyOf(entry), fileName: entry.name })
    : undefined;
  const reset = () => { setWords(''); setPage(0); };

  return <Stack>
    {selected && <BackLink to="/tools" onClick={reset}>{t('ux.tools.title')}</BackLink>}
    <PageHead title={personal?.name ?? (topic ? titleOf(topic.id) : t('ux.tools.title'))}
      sub={selected ? undefined : t('ux.tools.intro')}
      action={personal && folders.ready
        ? <Button onClick={() => setEdit({ folder: personal })}>{t('ux.tools.folder.rename')}</Button>
        : <ButtonLink primary icon={Plus} to="/tools/new">{t('ux.tools.new.title')}</ButtonLink>} />
    <FileImport>{(choose, busy) => <div className="flex flex-wrap gap-2">
      <SearchField className="min-w-0 flex-1" label={t('ux.tools.search')} value={words} onChange={event => {
        setWords(event.target.value);
        setPage(0);
      }} />
      {!selected && <Button disabled={busy} onClick={choose}><FileUp size={18} aria-hidden="true" />{t('ux.tools.file.choose')}</Button>}
    </div>}</FileImport>
    {folders.failed && <Notice tone="warn">
      <p>{t('ux.tools.folder.failed')}</p>
      <Button onClick={() => void folders.reload()}>{t('ux.tools.folder.retry')}</Button>
    </Notice>}
    {selected || search ? <>
      {selected && !inFolder && !folders.ready && !folders.failed && <Spinner />}
      {selected && !inFolder && folders.ready && <Notice tone="warn">{t('ux.tools.folder.missing')}</Notice>}
      {(!selected || inFolder) && <Section title={search ? t('ux.tools.folder.results') : t('ux.tools.folder.filesTitle')}>
        {found.length > 0 ? <FileCards entries={found.slice(currentPage * PAGE_SIZE, (currentPage + 1) * PAGE_SIZE)} onAssign={assign} />
          : <Card>
            <p>{t(search ? 'ux.tools.noMatch' : 'ux.tools.folder.empty')}</p>
            {search && <Button onClick={reset}>{t('ux.tools.folder.reset')}</Button>}
          </Card>}
        {pages > 1 && <Actions className="mt-3">
          <Button disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>{t('ux.tools.folder.previous')}</Button>
          <span aria-live="polite">{t('ux.tools.folder.page', { page: currentPage + 1, total: pages })}</span>
          <Button disabled={currentPage + 1 === pages} onClick={() => setPage(currentPage + 1)}>{t('ux.tools.folder.next')}</Button>
        </Actions>}
      </Section>}
    </> : <>
      <Section title={t('ux.tools.folder.own')} aside={<Button disabled={!folders.ready || folders.items.length >= 30} onClick={() => setEdit({})}>
        <FolderPlus size={18} aria-hidden="true" />{t('ux.tools.folder.new')}
      </Button>}>
        <Stack>
          {folders.items.length > 0 && <Rows>{folders.items.map(folder => <Row key={folder.id} icon={Folder}
            title={folder.name} value={countOf(filesIn(folder.files).length)} to={folderPath(`own-${folder.id}`)} onClick={reset} />)}</Rows>}
          {overview.data.drafts.length > 0 && <Rows>{overview.data.drafts.map(draft => <Row key={draft.draft_id} icon={PencilLine}
            title={draft.name || t('ux.decide.unnamed')} sub={t('ux.tools.draftSub')} to={draftPath(draft.draft_id)} />)}</Rows>}
          {own.length > 0 && <FileCards entries={own} onAssign={assign} />}
          {folders.ready && !folders.items.length && !overview.data.drafts.length && !own.length &&
            <Card><p>{t('ux.tools.folder.ownEmpty')}</p></Card>}
        </Stack>
      </Section>
      {topics.length > 0 && <Section title={t('ux.tools.folder.shipped')}>
        <div className="grid gap-2 md:grid-cols-2 2xl:grid-cols-4">
          {topics.map(folder => <Rows key={folder.id}><Row icon={Folder} title={titleOf(folder.id)}
            value={countOf(folder.entries.length)} to={folderPath(folder.id)} onClick={reset} /></Rows>)}
        </div>
      </Section>}
      <Rows>
        <Row icon={Cable} title={t('ux.tools.usable.title')} sub={t('ux.tools.usable.row')} to="/tools/usable" />
        <Row icon={History} title={t('ux.ai.own.title')} sub={t('ux.ai.own.sub')} to="/tools/changes" />
        <Row icon={ShieldCheck} title={t('ux.tools.limits.title')} sub={t('ux.tools.limits.row')} to="/tools/limits" />
      </Rows>
    </>}
    {edit && <ToolFolderDialog edit={edit} list={folders} close={() => setEdit(undefined)} />}
  </Stack>;
}
