import { useQueryClient } from '@tanstack/react-query';
import { useRef, useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router';
import { Actions, Card } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Notice } from '@/components/ui/layout';
import { extensions } from '@/features/changes/library';
import { t } from '@/i18n';
import { refusalText, type Plan } from './server';
import { draftPath } from './tools';

const MAX_BYTES = 2 * 1024 * 1024;

/**
 * Reads a tool or blueprint file. A file is only looked at first; opening it keeps
 * it as a draft, so nothing is active. A saved bundle is already a draft.
 */
export function FileImport({ children }: { children: (choose: () => void, busy: boolean) => ReactNode }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [found, setFound] = useState<{ source: string; name: string }>();
  const run = async (fn: () => Promise<void>) => {
    setBusy(true); setError('');
    try { await fn(); } catch (failure) { setFound(undefined); setError(failure instanceof TypeError || failure instanceof SyntaxError || failure instanceof RangeError ? t('ux.tools.file.unreadable') : refusalText(failure)); }
    finally { setBusy(false); }
  };
  const opened = async (draftId: string) => { await client.invalidateQueries({ queryKey: ['extensions'] }); void navigate(draftPath(draftId)); };
  const read = (file: File) => run(async () => {
    if (file.size > MAX_BYTES) throw new RangeError('file_too_large');
    const text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
    if (file.name.endsWith('.json')) await opened((await extensions<{ draft_id: string }>('import', { bundle: JSON.parse(text) })).draft_id);
    else setFound({ source: text, name: (await extensions<Plan>('check', { source: text, bindings: [] })).form.text.name });
  });
  const open = () => run(async () => {
    const draft = await extensions<{ draft_id: string }>('create', { source: found!.source });
    setFound(undefined);
    await opened(draft.draft_id);
  });
  return <>
    {children(() => input.current?.click(), busy)}
    <input ref={input} type="file" className="sr-only" tabIndex={-1} accept=".yaml,.yml,.py,.json" aria-label={t('ux.tools.file.choose')} onChange={event => { const file = event.target.files?.[0]; if (file) void read(file); event.target.value = ''; }} />
    {error && <Notice tone="bad">{error}</Notice>}
    <Dialog open={!!found} onOpenChange={open => !open && setFound(undefined)} title={t('ux.tools.file.title')}>
      {found && <>
        <Card><p>{found.name}</p><p className="ux-small">{t('ux.tools.file.inactive')}</p></Card>
        <Actions className="mt-4">
          <Button onClick={() => setFound(undefined)}>{t('ux.tools.cancel')}</Button>
          <Button variant="primary" disabled={busy} onClick={() => void open()}>{t('ux.tools.file.open')}</Button>
        </Actions>
      </>}
    </Dialog>
  </>;
}
