import { useState, type ReactNode } from 'react';
import { Button } from '@/components/ui/button';
import { Input, Select } from '@/components/ui/form';
import { FieldControl } from '@/components/field/FieldControl';
import type { FieldErrors } from '@/components/field/model';
import { t } from '@/i18n';
import { freeKey, type Add, type Group } from './structure';
import { addition, type Fields } from './useFields';

function AddRow({ add, fields }: { add: Add; fields: Fields }) {
  const [key, setKey] = useState('');
  const [tool, setTool] = useState('');
  const push = () => {
    const { path, value } = addition(add, key || undefined, words => freeKey(fields.value!, add.path, words), tool || undefined);
    setKey(''); setTool('');
    fields.change(path, value);
  };
  return <div className="flex flex-wrap gap-2">
    {add.named && <Input className="min-h-11 min-w-40 flex-1" aria-label={t('ux.tools.newName', { name: add.label })} placeholder={t('ux.tools.newNamePlaceholder')} value={key} onChange={event => setKey(event.target.value)} />}
    {add.choices && <Select className="min-h-11 min-w-40 flex-1" aria-label={add.label} value={key} onChange={event => setKey(event.target.value)}>
      <option value="">{t('field.choice.empty')}</option>
      {add.choices.map(choice => <option key={choice.value} value={choice.value}>{choice.label}</option>)}
    </Select>}
    {add.tools && <Select className="min-h-11 min-w-40 flex-1" aria-label={t('ux.tools.step.with')} value={tool} onChange={event => setTool(event.target.value)}>
      <option value="">{t('ux.tools.step.formula')}</option>
      {add.tools.map(choice => <option key={choice.value} value={choice.value}>{choice.label}</option>)}
    </Select>}
    <Button disabled={(add.named || !!add.choices) && !key.trim()} aria-label={add.label} onClick={push}>{t('extensions.row.addShort')}</Button>
  </div>;
}

const faulty = (group: Group, errors: FieldErrors): boolean => group.leaves.some(leaf => errors[leaf.model.name]) || group.groups.some(child => faulty(child, errors));

/** A part you open when you need it. It stands open when it is new or something in it is wrong. */
function Fold({ title, start, wrong, children }: { title: string; start: boolean; wrong: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(start);
  return <details open={open || wrong} onToggle={event => setOpen(event.currentTarget.open)} className="border-l border-line pl-3">
    <summary className="min-h-11 cursor-pointer py-2.5 font-medium [overflow-wrap:anywhere]">{title}</summary>
    {children}
  </details>;
}

/** One part of a file: its fields, its sub-parts and the buttons that add or remove. `fold` closes the sub-parts. */
export function FieldGroup({ group, fields, errors, level = 2, fold, bare }: { group: Group; fields: Fields; errors: FieldErrors; level?: number; fold?: boolean; bare?: boolean }) {
  const [known] = useState(() => new Set(group.groups.map(child => child.path.join('/'))));
  const Title = level === 2 ? 'h2' : 'h3';
  return <section className="space-y-3">
    {group.title && !bare && <Title className={level === 2 ? 'ux-h2' : 'font-medium [overflow-wrap:anywhere]'}>{group.title}</Title>}
    {group.help && level === 2 && <p className="ux-small">{group.help}</p>}
    {group.leaves.length > 0 && <div className="grid gap-3 sm:grid-cols-2">
      {group.leaves.map(leaf => <FieldControl key={leaf.model.name} model={leaf.model} value={fields.raw[leaf.model.name] ?? leaf.value} errors={errors[leaf.model.name]} onChange={value => fields.setLeaf(leaf, value)} />)}
    </div>}
    {group.groups.map(child => {
      const key = child.path.join('/');
      return fold
        ? <Fold key={key} title={child.title} start={!known.has(key)} wrong={faulty(child, errors)}><FieldGroup group={child} fields={fields} errors={errors} level={level + 1} bare /></Fold>
        : <div key={key} className="border-l border-line pl-3"><FieldGroup group={child} fields={fields} errors={errors} level={level + 1} /></div>;
    })}
    {group.drop?.map(entry => <Button key={entry.path.join('/')} variant="ghost" onClick={() => fields.change(entry.path, undefined)}>{t('ux.tools.remove', { name: entry.label })}</Button>)}
    {group.remove && <Button variant="ghost" onClick={() => fields.change(group.remove!, undefined)}>{t('ux.tools.remove', { name: group.title })}</Button>}
    {group.add && <AddRow add={group.add} fields={fields} />}
  </section>;
}

export const focusFirstProblem = () => requestAnimationFrame(() => document.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus());
