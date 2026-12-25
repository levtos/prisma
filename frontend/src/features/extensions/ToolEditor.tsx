import { useQueryClient } from '@tanstack/react-query';
import { Play } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Actions, BackLink, ButtonLink, Card, Grid, Hero, PageHead, Row, Rows, Section, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Notice } from '@/components/ui/layout';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { extensions } from '@/features/changes/library';
import type { FieldErrors } from '@/components/field/model';
import { t } from '@/i18n';
import { FieldGroup, focusFirstProblem } from './FieldGroups';
import { FileImport } from './FileImport';
import { answerText, refusalText, type Form, type Plan, type Result } from './server';
import { findProblems, portLeaf, sections, type Data, type Group, type Port } from './structure';
import { draftPath, filePath, type Entry } from './tools';
import type { ToolFile } from './useToolFile';

/** The values a blueprint starts with; how each one is asked stays on the steps page. */
function startValues(document: Data): Group {
  const settings = (document.settings ?? {}) as Record<string, Port>;
  return { path: ['settings'], title: '', groups: [], leaves: Object.entries(settings).map(([name, port]) => portLeaf(['settings', name, 'default'], port.default, { ...port, required: port.default != null })) };
}

/** The answer the file itself names as an example; it follows your wording at once. */
export function exampleAnswer(document: Data): string | null {
  const form = document as unknown as Form;
  const cases = (document.tests as { cases?: { expect?: Result }[] } | undefined)?.cases ?? [];
  const found = cases.find(row => row.expect?.status === 'valid' && [...form.text.diagnosis.matchAll(/\{([a-z0-9_]+)\}/g)].every(match => row.expect![match[1]!] !== undefined));
  return found ? answerText(form, found.expect) : null;
}

function download(name: string, content: unknown) {
  const link = window.document.createElement('a');
  link.href = URL.createObjectURL(new Blob([JSON.stringify(content)], { type: 'application/json' }));
  link.download = `${name}.json`; link.click(); URL.revokeObjectURL(link.href);
}

/** Saving as a draft, shared by both editor pages. */
function useSave(file: ToolFile) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const [errors, setErrors] = useState<FieldErrors>({});
  const guard = useEditorGuard(file.fields.dirty, file.fields.reset, busy, file.fields.reset, file.route);

  /** Checks every field of the file, so a problem on the other page is not overlooked. */
  const check = () => {
    const found = findProblems(sections(file.document!, file.schema!, file.context), file.fields.raw);
    setErrors(found); setSaved(false);
    if (Object.keys(found).length) { focusFirstProblem(); return false; }
    return true;
  };
  const save = async () => {
    setBusy(true); setError('');
    try {
      const draft = await extensions<{ draft_id: string }>(file.kind === 'draft' ? 'edit' : 'create', { ...file.source, document: file.document });
      await client.invalidateQueries({ queryKey: ['extensions'] });
      setAsking(false); setSaved(true);
      if (file.kind === 'file') { guard.finish(); void navigate(draftPath(draft.draft_id)); }
      else file.fields.reset();
    } catch (failure) { setAsking(false); setError(refusalText(failure)); }
    finally { setBusy(false); }
  };

  const dialog = <Dialog open={asking} onOpenChange={setAsking} title={t('ux.tools.save.title')}>
    {asking && <>
      <Card><p>{t('ux.tools.save.what', { name: (file.document as unknown as Form).text.name })}</p><p className="ux-small">{t('ux.tools.save.draftOnly')}</p></Card>
      <Actions className="mt-4">
        <Button onClick={() => setAsking(false)}>{t('ux.tools.cancel')}</Button>
        <Button variant="primary" disabled={busy} onClick={() => void save()}>{t('ux.tools.save.confirm')}</Button>
      </Actions>
    </>}
  </Dialog>;

  const problems = Object.keys(errors).length;
  const notices = <>
    {problems > 0 && <Notice tone="bad">{t('ux.tools.problems', { count: problems })}</Notice>}
    {error && <Notice tone="bad">{error}</Notice>}
    {saved && <p role="status" className="ux-small">{t('ux.tools.save.done')}</p>}
  </>;
  return { errors, check, ask: () => { if (check()) setAsking(true); }, dialog, notices, setError };
}

function VersionList({ entry, current, open, onClose }: { entry: Entry | undefined; current: string; open: boolean; onClose: () => void }) {
  return <Dialog open={open} onOpenChange={shown => !shown && onClose()} title={t('ux.tools.versions.title')}>
    {entry && <Rows>{entry.versions.map(row => <Row key={row.target} title={t('ux.tools.versions.row', { version: row.version })} value={row.target === current ? t('ux.tools.versions.here') : undefined} to={filePath(row.target)} onClick={onClose} />)}</Rows>}
  </Dialog>;
}

export function ToolEditor({ file }: { file: ToolFile }) {
  const navigate = useNavigate();
  const save = useSave(file);
  const [history, setHistory] = useState(false);
  const document = file.document!;
  const form = document as unknown as Form & { id: string; version: number };
  const entry = [...file.catalog?.blueprints ?? [], ...file.catalog?.tools ?? []].find(row => row.id === form.id && (row.kind === 'tool') === file.isTool);
  const values = startValues(document);
  const spec = sections(document, file.schema!, file.context).filter(group => group.path[0] === 'spec');
  const example = exampleAnswer(document);
  const target = `${file.isTool ? 'tool:' : ''}${form.id}@${form.version}`;
  const save_as_file = async () => {
    save.setError('');
    try { download(target.replace(':', '-'), await extensions('export', { target: file.key })); } catch (failure) { save.setError(refusalText(failure)); }
  };

  return <>
    <BackLink to="/tools">{t('ux.tools.title')}</BackLink>
    <PageHead title={form.text.name} sub={t(file.kind === 'draft' ? 'ux.tools.edit.draftSub' : 'ux.tools.edit.sub')} />
    <Grid>
      <Stack>
        <Card>
          <h2 className="ux-h2">{t('ux.tools.edit.what')}</h2>
          {file.python && <p className="ux-small">{t('ux.tools.edit.program')}</p>}
          {values.leaves.length > 0 && <FieldGroup group={values} fields={file.fields} errors={save.errors} level={3} />}
          {spec.map(group => <FieldGroup key={group.path.join('/')} group={group} fields={file.fields} errors={save.errors} level={3} />)}
          {values.leaves.length + spec.length === 0 && <p className="ux-small">{t('ux.tools.edit.nothing')}</p>}
          <TextLink to={`${file.route}/steps`}>{t('ux.tools.edit.steps')}</TextLink>
        </Card>
        {save.notices}
        <Actions>
          <Button onClick={save.ask}>{t('ux.tools.edit.save')}</Button>
          <Button variant="primary" onClick={() => { if (save.check()) void navigate(`${file.route}/effects`); }}>{t('ux.tools.effects.title')}</Button>
        </Actions>
      </Stack>
      <Stack>
        <Section title={t('ux.tools.edit.looks')}>
          <Card>
            <Hero sub={(document.text as { description?: string }).description}>{example ?? form.text.name}</Hero>
            <Actions><ButtonLink icon={Play} to={`${file.route}/try`}>{t('ux.tools.edit.try')}</ButtonLink><ButtonLink to={`${file.route}/real`}>{t('ux.tools.real.short')}</ButtonLink></Actions>
          </Card>
        </Section>
        <Rows>
          <Row title={t('ux.tools.text.title')} sub={t('ux.tools.text.row')} to={`${file.route}/text`} />
          {file.kind === 'file' && <Row title={t('ux.tools.edit.copy')} sub={t('ux.tools.edit.copy.sub')} to={`/tools/new?from=${encodeURIComponent(file.key)}`} />}
          <FileImport>{(choose, busy) => <Row title={t('ux.tools.edit.import')} onClick={busy ? undefined : choose} />}</FileImport>
          {entry && entry.versions.length > 1 && <Row title={t('ux.tools.edit.versions')} onClick={() => setHistory(true)} />}
          <Row title={t('ux.tools.edit.others')} to={`${file.route}/chain`} />
          {file.kind === 'file' && <Row title={t('ux.tools.edit.export')} onClick={() => void save_as_file()} />}
        </Rows>
      </Stack>
    </Grid>
    {save.dialog}
    <VersionList entry={entry} current={file.key} open={history} onClose={() => setHistory(false)} />
  </>;
}

/** What goes in, what happens and what comes out, plus the examples that must hold. */
export function ToolSteps({ file }: { file: ToolFile }) {
  const save = useSave(file);
  const [result, setResult] = useState('');
  const [busy, setBusy] = useState(false);
  const groups = sections(file.document!, file.schema!, file.context);
  const part = (key: string) => groups.filter(group => group.path[0] === key);
  const prove = async () => {
    if (!save.check()) return;
    setBusy(true); setResult(''); save.setError('');
    try { const plan = await extensions<Plan>('check', { ...file.request(), bindings: [] }); setResult(t('ux.tools.steps.passed', { count: plan.cases.length })); }
    catch (failure) { save.setError(refusalText(failure)); }
    finally { setBusy(false); }
  };
  const block = (title: string, keys: string[]) => {
    const found = keys.flatMap(part);
    return found.length > 0 && <Card>
      <h2 className="ux-h2">{title}</h2>
      {found.map(group => <FieldGroup key={group.path.join('/')} group={group} fields={file.fields} errors={save.errors} level={3} fold bare={found.length === 1} />)}
    </Card>;
  };
  return <>
    <BackLink to={file.route}>{(file.document as unknown as Form).text.name}</BackLink>
    <PageHead title={t('ux.tools.steps.title')} sub={t('ux.tools.steps.sub')} />
    <Grid>
      <Stack>
        {block(t('ux.tools.steps.need'), ['inputs', 'settings'])}
        {block(t('ux.tools.steps.do'), ['compute', 'schedule', 'attach'])}
        {block(t('ux.tools.steps.out'), ['outputs', 'text'])}
      </Stack>
      <Stack>
        {block(t('ux.tools.steps.tests'), ['tests'])}
        <Card>
          {save.notices}
          {result && <p role="status" className="text-ok">{result}</p>}
          <Actions>
            <Button onClick={save.ask}>{t('ux.tools.edit.save')}</Button>
            <Button variant="primary" disabled={busy} onClick={() => void prove()}>{t('ux.tools.steps.prove')}</Button>
          </Actions>
        </Card>
      </Stack>
    </Grid>
    {save.dialog}
  </>;
}
