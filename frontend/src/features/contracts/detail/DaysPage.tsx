import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, PageHead, Row, Rows, Stack } from '@/components/ui/blocks';
import { Field, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';
import { formatDate, formatTime } from '@/lib/format';
import type { FieldValue } from '@/lib/types';
import { clockOf, spanOf } from '@/lib/when';
import { seriesNames, seriesTitle, valueText } from './changes';
import type { Detail } from './useDetail';

interface Change { at: string; status: string | null; value: unknown }
interface Item { field: string; period: string; known_s?: number; average?: number; minimum?: number; minimum_at?: string; maximum?: number; maximum_at?: string; gaps?: [string, string][]; changes?: Change[]; change_count?: number }
interface Days { by: 'day' | 'month' | 'year'; items: Item[]; condensed_until: string | null }

export const useDays = (id: string, by: Days['by'], year?: string) => useQuery({
  queryKey: ['history-days', id, by, year], staleTime: 300_000, enabled: by !== 'day' || !!year,
  queryFn: ({ signal }) => api<Days>(`history/days?${new URLSearchParams({ contract_id: id, by, ...(year ? { since: `${year}-01-01`, until: `${year}-12-31` } : {}) })}`, { signal }),
});

const month = new Intl.DateTimeFormat('de-DE', { timeZone: 'UTC', month: 'long', year: 'numeric' });
const monthText = (period: string) => month.format(Date.parse(period)); // a plain date is midnight UTC

/** What stays of the time before the last 365 days: one value per day, without its reasons. */
export function DaysPage({ detail }: { detail: Detail }) {
  const years = useDays(detail.id, 'year');
  const [year, setYear] = useState(''); const [by, setBy] = useState<'day' | 'month'>('month'); const [field, setField] = useState('');
  const known = [...new Set((years.data?.items ?? []).map(item => item.period.slice(0, 4)))].sort().reverse();
  const shown = year || known[0];
  const rows = useDays(detail.id, by, shown);
  const names = seriesNames(detail); const stored = new Set((years.data?.items ?? []).map(item => item.field));
  const fields = [...new Set([...names.core, ...names.more, ...stored])].filter(name => stored.has(name)); const name = field || fields[0];
  const items = (rows.data?.items ?? []).filter(item => item.field === name);
  const said = (value: unknown, status = 'valid') => status !== 'valid' && status !== 'held' ? t('ux.ask.unknown') : valueText(detail.asked.typeId, name!, { status, value, quality: 'healthy', reasons: [], evidence: [] } as FieldValue, detail.fields[name!]);
  const changeText = (change: Change) => `${clockOf(change.at)} ${change.status === null ? t('ux.history.gap') : said(change.value, change.status)}`;
  const line = (item: Item) => item.average !== undefined
    ? [t('ux.days.lowest', { value: said(item.minimum), at: by === 'day' ? clockOf(item.minimum_at!) : formatTime(item.minimum_at) }), t('ux.days.highest', { value: said(item.maximum), at: by === 'day' ? clockOf(item.maximum_at!) : formatTime(item.maximum_at) }), missing(item)].filter(Boolean).join(' · ')
    : item.changes ? item.changes.map(changeText).join(' · ') : item.change_count ? t(item.change_count === 1 ? 'ux.days.oneChange' : 'ux.days.changes', { count: item.change_count }) : t('ux.history.none');
  return <>
    <PageHead title={t('ux.days.title')} sub={t('ux.contract.named', { name: detail.asked.name })} />
    <Stack>
      <Notice tone="info">{t('ux.days.note')}</Notice>
      {years.isPending ? <Spinner /> : years.isError ? <Notice tone="bad">{describeError(years.error)}</Notice> : !known.length ? <Card><p>{t('ux.days.none')}</p></Card> : <>
        <Card><div className="grid gap-3 sm:grid-cols-3">
          <Field label={t('ux.days.year')}>{props => <Select {...props} value={shown} onChange={event => setYear(event.target.value)}>{known.map(value => <option key={value}>{value}</option>)}</Select>}</Field>
          <Field label={t('ux.days.step')}>{props => <Select {...props} value={by} onChange={event => setBy(event.target.value === 'day' ? 'day' : 'month')}><option value="month">{t('ux.days.months')}</option><option value="day">{t('ux.days.days')}</option></Select>}</Field>
          <Field label={t('ux.days.value')}>{props => <Select {...props} value={name} onChange={event => setField(event.target.value)}>{fields.map(value => <option key={value} value={value}>{seriesTitle(detail, value)}</option>)}</Select>}</Field>
        </div></Card>
        {rows.isPending ? <Spinner /> : rows.isError ? <Notice tone="bad">{describeError(rows.error)}</Notice> : !items.length ? <Card><p>{t('ux.history.none')}</p></Card>
          : <Rows>{items.map(item => <Row key={item.period} title={by === 'day' ? formatDate(item.period) : monthText(item.period)} sub={line(item)} value={item.average === undefined ? undefined : t('ux.days.average', { value: said(Math.round(item.average * 100) / 100) })} />)}</Rows>}
      </>}
    </Stack>
  </>;
}

const missing = (item: Item) => {
  const span = (item.gaps ?? []).reduce((sum, [from, to]) => sum + Date.parse(to) - Date.parse(from), 0);
  return span >= 60_000 ? t('ux.days.missing', { span: spanOf(span) }) : '';
};
