import { ArrowDown, ArrowUp, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Actions, Card, TextButton } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Field, Input } from '@/components/ui/form';
import { Notice } from '@/components/ui/layout';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { useHouseholdList } from '@/lib/householdList';
import { deepEqual } from '@/lib/json';
import { uuid } from '@/lib/uuid';

const FIELDS = ['q', 'room', 'category', 'type', 'health', 'enabled', 'area'] as const;
export type Choice = Partial<Record<(typeof FIELDS)[number], string>>;
export interface SavedFilter { id: string; name: string; filter: Choice }

export const useSavedFilters = () => useHouseholdList<SavedFilter>('contract_filters');
/** Only what narrows the list; "all" is the absence of a field. */
export const choiceOf = (values: Choice): Choice => Object.fromEntries(FIELDS.flatMap(key => values[key] && values[key] !== 'all' ? [[key, values[key]]] : []));
export const sameChoice = (left: Choice, right: Choice) => deepEqual(choiceOf(left), choiceOf(right));

/** Below the filter's fields: keep this choice as a button of its own. */
export function KeepFilter({ choice, onSaved }: { choice: Choice; onSaved: () => void }) {
  const { items, version, ready, save } = useSavedFilters(); const [name, setName] = useState('');
  const known = items.find(item => sameChoice(item.filter, choice)); const clean = name.trim();
  const taken = items.some(item => item.name.toLocaleLowerCase('de') === clean.toLocaleLowerCase('de'));
  if (!ready || !Object.keys(choice).length) return null;
  if (known) return <p className="ux-small">{t('ux.filters.known', { name: known.name })}</p>;
  return <Card note className="space-y-3">
    <Field label={t('ux.filters.name')} hint={t('ux.filters.name.hint')} errors={taken ? [{ code: 'taken', message: t('ux.filters.taken') }] : []}>{props => <Input {...props} maxLength={40} value={name} onChange={event => setName(event.target.value)} />}</Field>
    {save.isError && <Notice tone="bad">{describeError(save.error)}</Notice>}
    <Actions><Button disabled={!clean || taken || save.isPending} disabledReason={taken ? undefined : t('ux.filters.nameFirst')} onClick={() => save.mutate({ version, items: [...items, { id: uuid(), name: clean, filter: choice }] }, { onSuccess: () => { setName(''); onSaved(); } })}>{t('ux.filters.keep')}</Button></Actions>
  </Card>;
}

/** Rename, move and delete. Nothing changes before "Speichern". */
export function ArrangeFilters({ onClose }: { onClose: () => void }) {
  const { items, version, save } = useSavedFilters(); const [seen, setSeen] = useState({ items, version }); const [draft, setDraft] = useState(items); const [said, setSaid] = useState('');
  const move = (from: number, to: number) => {
    const next = [...draft]; const [item] = next.splice(from, 1); next.splice(to, 0, item!); setDraft(next);
    setSaid(t('ux.arrange.said', { name: item!.name, position: to + 1, count: next.length }));
  };
  const names = draft.map(item => item.name.trim().toLocaleLowerCase('de')); const wrong = (index: number) => !names[index] ? t('ux.filters.nameFirst') : names.indexOf(names[index]!) !== index ? t('ux.filters.taken') : '';
  const changed = !deepEqual(draft, seen.items);
  return <Dialog open onOpenChange={open => !open && onClose()} title={t('ux.filters.title')} description={t('ux.filters.sub')} footer={<>
    <Button onClick={onClose}>{t('common.cancel')}</Button>
    <Button variant="primary" disabled={!changed || draft.some((_, index) => wrong(index)) || save.isPending} disabledReason={changed ? undefined : t('ux.sources.unchanged')} onClick={() => save.mutate({ version: seen.version, items: draft.map(item => ({ ...item, name: item.name.trim() })) }, { onSuccess: onClose })}>{t('ux.filters.save')}</Button></>}>
    <div className="grid gap-3">
      {!draft.length && <p>{t('ux.filters.none')}</p>}
      {draft.map((item, index) => <div key={item.id} className="flex items-start gap-1" role="group" aria-label={item.name}>
        <Field className="min-w-0 flex-1" label={t('ux.filters.nth', { number: index + 1 })} errors={wrong(index) ? [{ code: 'name', message: wrong(index) }] : []}>{props => <Input {...props} maxLength={40} value={item.name} onChange={event => setDraft(draft.map(row => row === item ? { ...row, name: event.target.value } : row))} />}</Field>
        <span className="mt-7 flex">
          <button type="button" className="ux-icon-button disabled:opacity-40" disabled={index === 0} aria-label={t('ux.arrange.up', { name: item.name })} onClick={() => move(index, index - 1)}><ArrowUp size={18} aria-hidden="true" /></button>
          <button type="button" className="ux-icon-button disabled:opacity-40" disabled={index === draft.length - 1} aria-label={t('ux.arrange.down', { name: item.name })} onClick={() => move(index, index + 1)}><ArrowDown size={18} aria-hidden="true" /></button>
          <button type="button" className="ux-icon-button" aria-label={t('ux.filters.delete', { name: item.name })} onClick={() => { setDraft(draft.filter(row => row !== item)); setSaid(t('ux.filters.deleted', { name: item.name })); }}><Trash2 size={18} aria-hidden="true" /></button>
        </span>
      </div>)}
      {save.isError && <Notice tone="bad">{describeError(save.error)} <TextButton onClick={() => { save.reset(); setSeen({ items, version }); setDraft(items); }}>{t('ux.filters.reload')}</TextButton></Notice>}
      <p role="status" className="ux-small min-h-5">{said}</p>
    </div>
  </Dialog>;
}
