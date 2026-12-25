import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { Actions, BackLink, Card, PageHead, Row, Rows, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Collapsible } from '@/components/ui/controls';
import { Textarea } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { extensions } from '@/features/changes/library';
import { t } from '@/i18n';
import { ApiError } from '@/lib/api';
import { refusalPlace, refusalText, type Plan } from './server';
import { draftPath, filePath } from './tools';

interface Stored { source: string; tools?: Record<string, string>; edit_no?: number; name?: string }
/** What a calculation may use; every entry explains itself in one line. */
const HELP = ['compare', 'join', 'select', 'either', 'known', 'round', 'floor', 'interpolate', 'elapsed', 'later', 'moment', 'now', 'concat', 'part', 'lower', 'contains', 'lookup', 'field', 'item', 'count', 'has'];

/** The whole file as text. It may stay unfinished in a draft; only a check says whether it works. */
export function ToolText({ kind, fileKey }: { kind: 'file' | 'draft'; fileKey: string }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const area = useRef<HTMLTextAreaElement>(null);
  const query = useQuery({ queryKey: ['extensions', 'text', kind, fileKey], queryFn: () => extensions<Stored>('show', kind === 'draft' ? { draft_id: fileKey } : { target: fileKey }), retry: false });
  const [typed, setTyped] = useState<string>();
  const [error, setError] = useState<unknown>();
  const [done, setDone] = useState('');
  const [busy, setBusy] = useState(false);
  const route = kind === 'draft' ? draftPath(fileKey) : filePath(fileKey);
  const text = typed ?? query.data?.source ?? '';
  const dirty = typed !== undefined && typed !== query.data?.source;
  const guard = useEditorGuard(dirty, () => setTyped(undefined), busy, () => setTyped(undefined), `${route}/text`);
  const tools = query.data?.tools;
  const file = { source: text, ...(tools && Object.keys(tools).length ? { tools } : {}) };

  const run = async (work: () => Promise<void>) => {
    setBusy(true); setError(undefined); setDone('');
    try { await work(); } catch (failure) { setError(failure); lead(failure); }
    finally { setBusy(false); }
  };
  /** A named line gets selected, so you see at once where to look. */
  const lead = (failure: unknown) => {
    const line = failure instanceof ApiError ? Number(/^line\.(\d+)$/.exec(failure.issues[0]?.path ?? '')?.[1]) : NaN;
    const field = area.current;
    if (!field || !line) return;
    const lines = text.split('\n'); const start = lines.slice(0, line - 1).reduce((sum, part) => sum + part.length + 1, 0);
    field.focus(); field.setSelectionRange(start, start + (lines[line - 1]?.length ?? 0));
  };
  const save = () => run(async () => {
    const draft = await extensions<{ draft_id: string }>(kind === 'draft' ? 'edit' : 'create', { ...file, renumber: true, ...(kind === 'draft' && { draft_id: fileKey, edit_no: query.data!.edit_no }) });
    await client.invalidateQueries({ queryKey: ['extensions'] });
    setTyped(undefined); setDone(t('ux.tools.save.done'));
    if (kind === 'file') { guard.finish(); void navigate(draftPath(draft.draft_id, 'text')); }
  });
  const check = () => run(async () => {
    const plan = await extensions<Plan>('check', { ...file, bindings: [] });
    setDone(t('ux.tools.steps.passed', { count: plan.cases.length }));
  });

  if (query.isError) return <><BackLink to="/tools">{t('ux.tools.title')}</BackLink><Notice tone="bad">{refusalText(query.error)}</Notice></>;
  if (!query.data) return <Spinner />;
  const place = refusalPlace(error);
  return <>
    <BackLink to={route}>{query.data.name || t('ux.decide.unnamed')}</BackLink>
    <PageHead title={t('ux.tools.text.title')} sub={t(kind === 'draft' ? 'ux.tools.text.draftSub' : 'ux.tools.text.sub')} />
    <Stack>
      <Card>
        <Textarea ref={area} aria-label={t('ux.tools.text.label')} aria-invalid={error !== undefined || undefined} spellCheck={false} autoCapitalize="off" autoCorrect="off" className="min-h-[60vh] text-sm" value={text} onChange={event => { setTyped(event.target.value); setDone(''); }} />
        {error !== undefined && <Notice tone="bad">{refusalText(error)}{place && <span className="block">{place}</span>}</Notice>}
        {done && <p role="status" className="text-ok">{done}</p>}
        <Actions>
          <Button disabled={busy} onClick={() => void check()}>{t('ux.tools.text.check')}</Button>
          <Button variant="primary" disabled={busy || !dirty} onClick={() => void save()}>{t('ux.tools.edit.save')}</Button>
        </Actions>
      </Card>
      {!dirty && <Rows><Row title={t('ux.tools.real.title')} sub={t('ux.tools.real.row')} to={`${route}/real`} /></Rows>}
      <Card><Collapsible title={t('ux.tools.text.help')}>
        <p>{t('ux.tools.text.helpIntro')}</p>
        <dl className="mt-3 space-y-3">{HELP.map(name => <div key={name}><dt><code className="[overflow-wrap:anywhere]">{t(`ux.tools.fn.${name}`)}</code></dt><dd className="ux-small">{t(`ux.tools.fn.${name}.sub`)}</dd></div>)}</dl>
      </Collapsible></Card>
    </Stack>
  </>;
}
