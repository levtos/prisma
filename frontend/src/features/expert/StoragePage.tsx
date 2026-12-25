import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Card, Grid, Hero, PageHead, Row, Rows, Section, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Checkbox, Collapsible } from '@/components/ui/controls';
import { ConfirmDialog } from '@/components/ui/dialog';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';
import { formatBytes, formatDate, formatNumber } from '@/lib/format';

type Kind = 'duplicates' | 'copies';
interface Preview { at: string; rows: number; remove?: number; gain_bytes: number; needed_bytes?: number; tables?: number; open?: Record<string, number> }
interface Entry { state: 'none' | 'checking' | 'ready' | 'running' | 'done' | 'stopped' | 'failed'; preview?: Preview; result?: { removed: number; freed_bytes: number }; error?: string }
interface Table { name: string; rows: number; table_bytes: number; index_bytes: number; row_bytes: number | null }
interface Care { available: boolean; waiting_for?: string; progress?: { kind: Kind; percent: number } | null; condense?: { enabled: boolean; until?: string }; duplicates?: Entry; copies?: Entry; full_since: string | null; older_rows: number }
export interface Storage { database_bytes: number; tables: Table[]; care: Care }

const GROUPS: [string, (name: string) => boolean][] = [
  ['copies', name => name.startsWith('cc_pre_b38_')],
  ['answers', name => ['contract_state_history', 'contract_confirmation', 'contract_history_day', 'contract_history_condensed'].includes(name)],
  ['readings', name => ['source_observation_history', 'cc_observation_index', 'cc_observation_rollup'].includes(name)],
  ['rest', () => true],
];
const total = (table: Table) => table.table_bytes + table.index_bytes;
const COUNTED = 100_000; // the server stops counting here

/** Where the space goes. Everything below only starts with a click, and only after a preview. */
export default function StoragePage() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['storage'], queryFn: ({ signal }) => api<Storage>('history/storage', { signal }), refetchInterval: state => state.state.data?.care.progress || ['checking', 'running'].some(step => [state.state.data?.care.duplicates?.state, state.state.data?.care.copies?.state].includes(step as Entry['state'])) ? 2_000 : 60_000 });
  const [error, setError] = useState(''); const [busy, setBusy] = useState(false);
  const act = async (path: string, body: Record<string, unknown> = {}) => {
    setBusy(true); setError('');
    try { await api(`history/care/${path}`, { method: 'POST', body }); await client.invalidateQueries({ queryKey: ['storage'] }); return true; }
    catch (failure) { setError(describeError(failure)); return false; }
    finally { setBusy(false); }
  };
  const data = query.data; const care = data?.care;
  const groups = new Map<string, number>();
  for (const table of data?.tables ?? []) { const group = GROUPS.find(([, belongs]) => belongs(table.name))![0]; groups.set(group, (groups.get(group) ?? 0) + total(table)); }
  const working = [care?.duplicates, care?.copies].some(entry => entry?.state === 'checking' || entry?.state === 'running');
  return <>
    <PageHead title={t('ux.storage.title')} sub={t('ux.storage.sub')} />
    {query.isPending ? <Spinner /> : query.isError ? <Notice tone="bad">{describeError(query.error)}</Notice> : <Grid>
      <Stack>
        <Card><Hero sub={t('ux.storage.size')}>{formatBytes(data!.database_bytes)}</Hero></Card>
        <Rows>{['answers', 'readings', 'copies', 'rest'].filter(group => groups.has(group)).map(group => <Row key={group} title={t(`ux.storage.group.${group}`)} value={formatBytes(groups.get(group)!)} />)}</Rows>
        <Card><Collapsible title={t('ux.storage.tables')}><ul className="divide-y divide-line">{data!.tables.map(table => <li key={table.name} className="py-2">
          <span className="flex flex-wrap justify-between gap-x-3"><code className="break-all text-sm">{table.name}</code><span>{formatBytes(total(table))}</span></span>
          <span className="ux-small">{t('ux.storage.table', { rows: formatNumber(table.rows, 0), row: table.row_bytes === null ? t('ux.storage.noRow') : formatBytes(table.row_bytes), index: formatBytes(table.index_bytes) })}</span>
        </li>)}</ul></Collapsible></Card>
      </Stack>
      <Section title={t('ux.storage.clean')}><Stack>
        {error && <Notice tone="bad">{error}</Notice>}
        {!care?.available ? <Card><p>{t(`ux.storage.waiting.${['history', 'database'].includes(care?.waiting_for ?? '') ? care!.waiting_for : 'versions'}`)}</p></Card> : <>
          {(['copies', 'duplicates'] as const).map(kind => <Cleanup key={kind} kind={kind} entry={care[kind] ?? { state: 'none' }} percent={care.progress?.kind === kind ? care.progress.percent : 0} locked={busy || working} act={act} />)}
          <Condense care={care} locked={busy} act={act} />
        </>}
      </Stack></Section>
    </Grid>}
  </>;
}

type Act = (path: string, body?: Record<string, unknown>) => Promise<boolean>;

function Cleanup({ kind, entry, percent, locked, act }: { kind: Kind; entry: Entry; percent: number; locked: boolean; act: Act }) {
  const [asking, setAsking] = useState(false); const [backup, setBackup] = useState(false); const [space, setSpace] = useState(false);
  const preview = entry.preview; const text = (key: string, values?: Record<string, string | number>) => t(`ux.storage.${kind}.${key}`, values);
  const open = Object.values(preview?.open ?? {}).reduce((sum, count) => sum + count, 0);
  const nothing = kind === 'copies' ? preview?.tables === 0 : preview?.remove === 0;
  const runs = entry.state === 'checking' || entry.state === 'running';
  const needsSpace = kind === 'duplicates';
  const ask = () => { setBackup(false); setSpace(false); setAsking(true); };
  return <Card>
    <h3 className="ux-h3">{t(`ux.storage.${kind}.title`)}</h3>
    <p>{text('text')}</p>
    {runs && <div role="status"><p>{t(`ux.storage.${entry.state}`, { percent })}</p><progress className="w-full" max={100} value={percent} aria-label={t(`ux.storage.${kind}.title`)} /></div>}
    {entry.state === 'ready' && preview && <p>{nothing ? text('nothing') : open ? text('open', { count: formatNumber(open, 0) }) : text('found', { remove: formatNumber(preview.remove ?? preview.rows, 0), rows: formatNumber(preview.rows, 0), gain: formatBytes(preview.gain_bytes) })}</p>}
    {entry.state === 'done' && <p className="text-ok">{entry.result ? t('ux.storage.done', { count: formatNumber(entry.result.removed, 0), freed: formatBytes(entry.result.freed_bytes) }) : t('ux.storage.doneShort')}</p>}
    {entry.state === 'stopped' && <p>{t('ux.storage.stopped')}</p>}
    {entry.state === 'failed' && <Notice tone="bad">{t(`ux.storage.error.${['disk_full', 'copies_not_proven', 'history_not_fully_read'].includes(entry.error ?? '') ? entry.error! : 'other'}`)}</Notice>}
    <div className="ux-actions">
      {runs ? <Button onClick={() => void act(`${kind}/stop`)}>{t('ux.storage.stop')}</Button> : <>
        {entry.state === 'ready' && !nothing && !open && <Button variant="danger" disabled={locked} onClick={ask}>{t('ux.storage.start')}</Button>}
        <Button disabled={locked} onClick={() => void act(`${kind}/preview`)}>{t(entry.state === 'none' ? 'ux.storage.preview' : 'ux.storage.again')}</Button>
      </>}
    </div>
    <ConfirmDialog open={asking} onOpenChange={setAsking} tone="danger" title={t(`ux.storage.${kind}.question`)} description={t(`ux.storage.${kind}.effect`)} confirmLabel={t('ux.storage.confirm')}
      confirmDisabled={!backup || needsSpace && !space} onConfirm={() => { setAsking(false); void act(`${kind}/start`, { preview_at: preview?.at, backup_confirmed: backup, ...(needsSpace ? { space_confirmed: space } : {}) }); }}>
      <div className="space-y-3">
        <Checkbox checked={backup} onCheckedChange={setBackup} label={t('ux.storage.backup')} />
        {needsSpace && <Checkbox checked={space} onCheckedChange={setSpace} label={t('ux.storage.space', { size: formatBytes(preview?.needed_bytes ?? 0) })} />}
      </div>
    </ConfirmDialog>
  </Card>;
}

function Condense({ care, locked, act }: { care: Care; locked: boolean; act: Act }) {
  const [asking, setAsking] = useState(false); const [backup, setBackup] = useState(false);
  const enabled = care.condense?.enabled ?? false; const since = care.full_since ? formatDate(care.full_since) : '';
  return <Card>
    <h3 className="ux-h3">{t('ux.storage.condense.title')}</h3>
    <p>{t('ux.storage.condense.text')}</p>
    <p className="ux-small">{care.older_rows ? t('ux.storage.condense.older', { count: care.older_rows > COUNTED ? t('ux.storage.condense.many') : formatNumber(care.older_rows, 0), since }) : t('ux.storage.condense.none', { since })}</p>
    {enabled && <p className="text-ok">{t('ux.storage.condense.on')}</p>}
    <div className="ux-actions"><Button disabled={locked} onClick={() => { if (enabled) void act('condense/off'); else { setBackup(false); setAsking(true); } }}>{t(enabled ? 'ux.storage.condense.stop' : 'ux.storage.condense.start')}</Button></div>
    <ConfirmDialog open={asking} onOpenChange={setAsking} tone="danger" title={t('ux.storage.condense.question')} description={t('ux.storage.condense.effect')} confirmLabel={t('ux.storage.condense.confirm')}
      confirmDisabled={!backup} onConfirm={() => { setAsking(false); void act('condense/on', { backup_confirmed: backup }); }}>
      <Checkbox checked={backup} onCheckedChange={setBackup} label={t('ux.storage.backup')} />
    </ConfirmDialog>
  </Card>;
}
