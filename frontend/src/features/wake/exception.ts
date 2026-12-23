import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { asObject, str } from '@/features/authoring/model';
import { t } from '@/i18n';
import { api, ApiError, describeError } from '@/lib/api';
import type { JsonObject } from '@/lib/json';
import { useActiveRevision } from '@/lib/queries';
import { uuid } from '@/lib/uuid';

export interface Exception { date: string; wake_time?: string; skip?: boolean }
const dayMonth = new Intl.DateTimeFormat('de-DE', { timeZone: 'UTC', day: 'numeric', month: 'long' });
export const dayName = (date: string) => /^\d{4}-\d{2}-\d{2}$/.test(date) ? dayMonth.format(Date.parse(`${date}T12:00:00Z`)) : '';
export const effectOf = (item: Exception | null) => !item ? t('ux.wake.day.byRule') : item.skip ? t('ux.wake.day.skip') : t('ux.time.clock', { time: item.wake_time ?? '' });

/** The one exception that is stored right now; a past or withdrawn one no longer counts. */
export function useException(sourceId: string | null, now: number) {
  const query = useQuery({ queryKey: ['evidence', sourceId], queryFn: () => api<JsonObject[]>(`evidence/${encodeURIComponent(sourceId!)}`), enabled: !!sourceId, retry: false });
  const row = query.data?.[0]; const entry = asObject(row?.manual); const value = asObject(row?.value_raw); const until = Date.parse(str(entry.valid_until));
  const active = !!entry.request_id && entry.revoked !== true && !(until <= now) && !!str(value.date);
  return { pending: !!sourceId && query.isPending, current: active ? { date: str(value.date), ...(value.skip === true ? { skip: true } : { wake_time: str(value.wake_time) }) } as Exception : null };
}

export type EntryState = 'idle' | 'busy' | 'unclear' | 'missing' | 'failed';
/** Enters or withdraws the exception. A lost answer is looked up by its id, never sent as a new entry. */
export function useExceptionEntry(sourceId: string, onDone: () => void) {
  const client = useQueryClient(); const active = useActiveRevision();
  const [state, setState] = useState<EntryState>('idle'); const [message, setMessage] = useState(''); const [body, setBody] = useState<JsonObject | null>(null);
  const path = `manual-sources/${encodeURIComponent(sourceId)}`;
  const settle = (response: JsonObject) => {
    if (response.status === 'accepted') { void client.invalidateQueries({ queryKey: ['evidence', sourceId] }); onDone(); return; }
    setMessage(t(response.reason === 'wake_time_nonexistent' ? 'somnus.gap' : response.reason === 'wake_time_past' ? 'somnus.past' : 'ux.wake.day.failed')); setState('failed');
  };
  const submit = async (request: JsonObject) => {
    setBody(request); setState('busy'); setMessage('');
    try { settle(await api<JsonObject>(`${path}/observations`, { method: 'POST', body: request })); }
    catch (failure) { if (failure instanceof ApiError && failure.status >= 400 && failure.status < 500) { setMessage(describeError(failure)); setState('failed'); } else setState('unclear'); }
  };
  const send = (value: Exception | null) => submit({ request_id: uuid(), expected_active_revision: active.data?.revision ?? 0, action: value ? 'set' : 'retract', value: value ? { ...value } : null, confirm_unbounded: false });
  const check = async () => {
    setState('busy');
    try { settle(await api<JsonObject>(`${path}/requests/${str(body?.request_id)}`)); }
    catch (failure) { setState(failure instanceof ApiError && failure.status === 404 ? 'missing' : 'unclear'); }
  };
  return { state, message, send, check, again: () => body && submit(body), reset: () => setState('idle') };
}
