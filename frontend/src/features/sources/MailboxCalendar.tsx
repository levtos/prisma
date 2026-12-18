import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Button } from '@/components/ui/button';
import { Notice, PageHeader, Spinner } from '@/components/ui/layout';
import { DraftEditor, useEditorBase } from '@/features/authoring/DraftEditor';
import { patchObject } from '@/features/authoring/ObjectActions';
import { asArray, asObject, str } from '@/features/authoring/model';
import { sourceHref } from '@/features/authoring/ObjectReadLinks';
import { t } from '@/i18n';
import { deepEqual, isObject } from '@/lib/json';
import { useActiveRevision } from '@/lib/queries';
import { describeError } from '@/lib/api';
import { CalendarSourceStatus } from './CalendarSourceStatus';

export function patternsFor(value: unknown): string[] {
  if (Array.isArray(value)) return value.map(String);
  return typeof value === 'string' && value !== '*Urlaub*' ? [value] : ['*Urlaub*', '*Krank*'];
}

function PatternEditor({ onClose }: { onClose: () => void }) {
  const base = useEditorBase();
  const owners = asArray(base.contracts).filter(isObject).filter(c => c.type_id === 'sleep.flow' && c.enabled !== false);
  const parameters = asObject(owners[0]?.parameters);
  const settings = asObject(parameters.wake_settings);
  const initial = patternsFor(settings.vacation_pattern);
  const [values, setValues] = useState(initial);
  if (owners.length !== 1) return <Notice tone="warn">{t('somnus.none')}</Notice>;
  const patterns = values.map(value => value.trim());
  return <DraftEditor title={t('somnus.patterns')} description={t('somnus.info')} base={base} input={values}
    dirty={!deepEqual(initial, patterns)} ready={patterns.every(Boolean)} onClose={onClose}
    plan={() => ({ config: patchObject(base, 'contracts', 'contract_id', str(owners[0]?.contract_id),
      { parameters: { ...parameters, wake_settings: { ...settings, vacation_pattern: patterns } } }) })}>
    {typeof settings.vacation_pattern === 'string' && settings.vacation_pattern !== '*Urlaub*' && <Notice tone="info">{t('somnus.custom')}</Notice>}
    {values.map((value, i) => <div className="mb-3 flex flex-wrap items-center gap-2" key={i}>
      <label className="flex flex-1 items-center gap-2">{t('somnus.pattern')} {i + 1}
        <input className="min-w-0 flex-1 rounded border border-line bg-transparent p-2" maxLength={256} required value={value}
          onChange={event => setValues(values.map((old,j) => i === j ? event.target.value : old))} />
      </label>
      <Button onClick={() => setValues(values.filter((_, j) => i !== j))}>{t('somnus.remove')}</Button>
    </div>)}
    <Button disabled={values.length >= 128} onClick={() => setValues([...values,''])}>{t('somnus.add')}</Button>
  </DraftEditor>;
}

export default function MailboxCalendar() {
  const active = useActiveRevision();
  const config = active.data?.config;
  const navigate = useNavigate();
  const [editing,setEditing] = useState(false);
  const sources = [...new Set(asArray(config?.bindings).filter(isObject)
    .filter(row => asObject(row.adapter).kind === 'ha_calendar').map(row => str(row.source_id)))];
  const owner = asArray(config?.contracts).filter(isObject).find(row => row.type_id === 'sleep.flow' && row.enabled !== false);
  return <>
    <PageHeader title={t('somnus.calendar')} description={t('somnus.mailbox')} actions={owner && <Button onClick={() => setEditing(true)}>{t('somnus.patterns')}</Button>} />
    {active.isPending ? <Spinner /> : active.error ? <Notice tone="bad">{describeError(active.error)}</Notice> :
      <div className="space-y-5">
        {!owner && <p>{t('somnus.none')}</p>}
        {!sources.length && <p>{t('somnus.empty')}</p>}
        {sources.map(id => {
          const source = asArray(config?.sources).filter(isObject).find(s => s.source_id === id);
          return <article key={id}>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold">{str(source?.display_name) || id}</h2>
              <Button size="sm" onClick={() => navigate(sourceHref(id))}>{t('somnus.edit')}</Button>
            </div>
            <CalendarSourceStatus sourceId={id} config={config} />
          </article>;
        })}
      </div>}
    {editing && <PatternEditor onClose={() => setEditing(false)} />}
  </>;
}
