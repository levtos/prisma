import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Row, Rows, Section } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/controls';
import { Dialog } from '@/components/ui/dialog';
import { Field, Input, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';
import { formatNumber } from '@/lib/format';

const TABLES = ['publication', 'command_log', 'deadline', 'diagnostic_event'] as const;
type Table = (typeof TABLES)[number];
interface Limit { days: number | null; suggested: number }
interface Storage { care: { available: boolean; waiting_for?: string; limits?: Record<Table, Limit> } }
const MIN = 30; const MAX = 3650;
const COUNTED = 100_000; // the server stops counting here

/** Everything Prisma writes down beside readings and answers. It stays until the owner chooses a span. */
export function LogLimits() {
  const query = useQuery({ queryKey: ['storage'], queryFn: ({ signal }) => api<Storage>('history/storage', { signal }) });
  const [asked, setAsked] = useState<Table | null>(null);
  const care = query.data?.care; const limits = care?.limits;
  return <Section title={t('ux.logs.title')}>
    <p className="ux-small">{t('ux.logs.sub')}</p>
    {query.isPending ? <Spinner /> : query.isError ? <Notice tone="bad">{describeError(query.error)}</Notice>
      : !care?.available || !limits ? <Notice>{t(`ux.storage.waiting.${['history', 'database'].includes(care?.waiting_for ?? '') ? care!.waiting_for : 'versions'}`)}</Notice>
        : <Rows>{TABLES.map(table => <Row key={table} title={t(`ux.logs.${table}`)} sub={t(`ux.logs.${table}.what`)} value={limits[table].days === null ? t('ux.logs.forever') : t('ux.logs.days', { days: limits[table].days })} onClick={() => setAsked(table)} />)}</Rows>}
    <p className="ux-small">{t('ux.logs.always')}</p>
    {asked && limits && <LimitDialog key={asked} table={asked} limit={limits[asked]} onClose={() => setAsked(null)} />}
  </Section>;
}

function LimitDialog({ table, limit, onClose }: { table: Table; limit: Limit; onClose: () => void }) {
  const client = useQueryClient();
  const [forever, setForever] = useState(limit.days === null); const [days, setDays] = useState(limit.days ?? limit.suggested);
  const [backup, setBackup] = useState(false); const [busy, setBusy] = useState(false); const [error, setError] = useState('');
  const valid = Number.isInteger(days) && days >= MIN && days <= MAX;
  const shorter = !forever && valid && (limit.days === null || days < limit.days);
  const older = useQuery({ queryKey: ['log-limit', table, days], enabled: shorter, retry: false, queryFn: () => api<{ rows: number }>('history/care/limits/preview', { method: 'POST', body: { table, days } }) });
  const save = async () => {
    setBusy(true); setError('');
    try { await api('history/care/limits/set', { method: 'POST', body: { table, days: forever ? null : days, backup_confirmed: backup } }); await client.invalidateQueries({ queryKey: ['storage'] }); onClose(); }
    catch (failure) { setError(describeError(failure)); setBusy(false); }
  };
  const rows = older.data?.rows ?? 0;
  const lost = rows > COUNTED ? t('ux.logs.olderMany') : rows === 0 ? t('ux.logs.olderNone') : rows === 1 ? t('ux.logs.olderOne') : t('ux.logs.older', { count: formatNumber(rows, 0) });
  const same = forever ? limit.days === null : days === limit.days;
  return <Dialog open onOpenChange={open => { if (!open) onClose(); }} title={t(`ux.logs.${table}`)} description={t(`ux.logs.${table}.what`)} footer={<>
    <Button onClick={onClose}>{t('common.cancel')}</Button>
    <Button variant={shorter ? 'danger' : 'primary'} disabled={busy || same || !forever && !valid || shorter && (!backup || !older.isSuccess)} onClick={() => void save()}>{t('ux.logs.save')}</Button>
  </>}>
    <div className="space-y-4">
      {error && <Notice tone="bad">{error}</Notice>}
      <Field label={t('ux.retention.question')}>{props => <Select {...props} value={forever ? 'keep' : 'limit'} onChange={event => { setForever(event.target.value === 'keep'); setBackup(false); }}>
        <option value="keep">{t('ux.logs.keep')}</option><option value="limit">{t('ux.logs.limit')}</option>
      </Select>}</Field>
      {!forever && <Field label={t('ux.logs.after')} hint={t('ux.logs.suggested', { days: limit.suggested })} errors={valid ? [] : [{ code: 'range', message: t('codes.invalid_history_limit') }]}>{props => <Input {...props} type="number" min={MIN} max={MAX} step={1} value={days || ''} onChange={event => { setDays(event.target.value === '' ? 0 : event.target.valueAsNumber); setBackup(false); }} />}</Field>}
      {shorter && (older.isError ? <Notice tone="bad">{describeError(older.error)}</Notice> : <p role="status" className={rows ? 'text-warn' : undefined}>{older.isSuccess ? lost : t('ux.logs.counting')}</p>)}
      {shorter && <Checkbox checked={backup} onCheckedChange={setBackup} label={t('ux.storage.backup')} />}
    </div>
  </Dialog>;
}
