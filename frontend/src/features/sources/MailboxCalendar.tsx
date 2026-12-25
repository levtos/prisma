import { readableName } from '@/features/ask/shipped';
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { StateCard } from '@/components/StateCard';
import { BackLink, ButtonLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Notice, PageHeader, Spinner } from '@/components/ui/layout';
import { DraftEditor, useEditorBase } from '@/features/authoring/DraftEditor';
import { patchWords, wordLists, wordOwner } from '@/features/mailbox/words';
import { asArray, asObject, str } from '@/features/authoring/model';
import { sourceHref } from '@/features/authoring/ObjectReadLinks';
import { t } from '@/i18n';
import { deepEqual, isObject } from '@/lib/json';
import { useActiveRevision } from '@/lib/queries';
import { describeError } from '@/lib/api';
import { CalendarSourceStatus } from './CalendarSourceStatus';

function PatternEditor({ onClose }: { onClose: () => void }) {
  const base = useEditorBase();
  const owner = wordOwner(base);
  const { lists: initial, keys, single, legacy, old } = wordLists(owner ?? {});
  const [values, setValues] = useState(initial);
  if (!owner) return <Notice tone="warn">{t('somnus.none')}</Notice>;
  const patterns = Object.fromEntries(keys.map(key => [key, values[key].map(p => p.trim())]));
  return <DraftEditor title={t('somnus.patterns')} description={t('somnus.info')} base={base} input={values}
    dirty={keys.some(key => !deepEqual(initial[key], patterns[key]))} ready={Object.values(patterns).flat().every(Boolean)} onClose={onClose}
    plan={() => ({ config: patchWords(base, owner, values) })}>
    {legacy && old.some(p => !['*urlaub*','*krank*'].includes(p.trim().toLowerCase())) && <Notice tone="info">{t('somnus.transfer')}</Notice>}
    {keys.map(key => {
      const rows = values[key];
      const update = (next: string[]) => setValues({...values, [key]:next});
      return <fieldset key={key} className="mb-4">
        <legend>{single ? t('somnus.patterns') : t('somnus.' + key)}</legend>
        {rows.map((value,i) => <div key={i} className="mb-3 flex flex-wrap items-center gap-2">
          <label className="flex flex-1 items-center gap-2">{t('somnus.pattern')} {i+1}
            <input className="min-w-0 flex-1 rounded border border-line bg-transparent p-2" maxLength={256} required value={value}
              onChange={event => update(rows.map((old,j) => i === j ? event.target.value : old))} />
          </label>
          <Button onClick={() => update(rows.filter((_,j) => i !== j))}>{t('somnus.remove')}</Button>
        </div>)}
        {!rows.length && initial[key].length > 0 && <Notice tone="warn">{t('somnus.cleared')}</Notice>}
        <Button disabled={rows.length >= 128} onClick={() => update([...rows,''])}>{t('somnus.add')}</Button>
      </fieldset>;
    })}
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
    <BackLink to="/mailbox/calendar">{t('ux.mailbox.back')}</BackLink>
    <PageHeader title={t('somnus.calendar')} description={t('somnus.mailbox')} actions={owner && <Button onClick={() => setEditing(true)}>{t('somnus.patterns')}</Button>} />
    {active.isPending ? <Spinner /> : active.error ? <Notice tone="bad">{describeError(active.error)}</Notice> :
      <div className="space-y-5">
        {!sources.length && <StateCard title={t('ux.calendar.none')} text={t('ux.calendar.none.text')} note={t('ux.calendar.none.note')}><ButtonLink primary to="/sources/devices?add=calendar">{t('ux.calendar.add')}</ButtonLink></StateCard>}
        {!owner && <p>{t('somnus.none')}</p>}
        {sources.map(id => {
          const source = asArray(config?.sources).filter(isObject).find(s => s.source_id === id);
          return <article key={id}>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold">{readableName(str(source?.display_name)) || t('ux.need.aCalendar')}</h2>
              <Button size="sm" onClick={() => navigate(sourceHref(id))}>{t('somnus.edit')}</Button>
            </div>
            <CalendarSourceStatus sourceId={id} config={config} />
          </article>;
        })}
      </div>}
    {editing && <PatternEditor onClose={() => setEditing(false)} />}
  </>;
}
