import { CircleHelp } from 'lucide-react';
import { useId, useState, type Ref } from 'react';
import { t } from '@/i18n';
import { Input, Select } from '@/components/ui/form';
import { cn } from '@/lib/utils';
import type { FieldError, FieldModel, FieldValue } from './model';

/** Above this many entries a list gets a field that narrows it. */
const LONG = 20;
const matches = (label: string, words: string) => label.toLocaleLowerCase('de').includes(words.trim().toLocaleLowerCase('de'));

interface Props {
  model: FieldModel;
  value: FieldValue | undefined;
  errors?: FieldError[];
  onChange: (value: FieldValue) => void;
  /** Lets the mask move focus to this control (error summary, first error). */
  inputRef?: Ref<HTMLInputElement | HTMLSelectElement>;
  disabled?: boolean;
}

/**
 * Label, control, unit, help and the error of one field. Help opens by tap and
 * keyboard (button with aria-expanded), never by hover alone. The unit is part of
 * the control's description, so a screen reader hears "Wert, Prozent".
 */
export function FieldControl({ model, value, errors = [], onChange, inputRef, disabled }: Props) {
  const id = useId();
  const [helpOpen, setHelpOpen] = useState(false);
  const [words, setWords] = useState('');
  const helpId = `${id}-help`;
  const errorId = `${id}-error`;
  const unitId = `${id}-unit`;
  const describedBy = [model.unit ? unitId : '', helpOpen ? helpId : '', errors.length ? errorId : ''].filter(Boolean).join(' ') || undefined;
  const invalid = errors.length > 0;
  const common = { id, disabled, 'aria-invalid': invalid || undefined, 'aria-describedby': describedBy, 'aria-required': model.required || undefined };

  return <div data-field={model.name} className="flex min-w-0 flex-col gap-1">
    <div className="flex min-h-6 items-center gap-1">
      <label htmlFor={id} className="text-sm font-medium text-fg [overflow-wrap:anywhere]">
        {model.label}{model.required && <span aria-hidden="true" className="text-bad"> *</span>}
      </label>
      <button type="button" aria-expanded={helpOpen} aria-controls={helpId} aria-label={t('field.help.toggle', { label: model.label })} onClick={() => setHelpOpen(open => !open)} className="inline-grid min-h-11 min-w-11 place-items-center rounded-[var(--radius-sm)] text-muted hover:bg-raised hover:text-fg">
        <CircleHelp size={16} aria-hidden="true" />
      </button>
    </div>
    {helpOpen && <p id={helpId} className="rounded-[var(--radius-sm)] border border-line bg-sunken px-3 py-2 text-sm text-muted">{model.help}</p>}
    {model.kind === 'bool'
      ? <div className="flex min-h-11 items-center">
        <input {...common} ref={inputRef as Ref<HTMLInputElement>} type="checkbox" checked={value === true} onChange={event => onChange(event.target.checked)} className="size-5 accent-[var(--primary)]" />
      </div>
      : model.kind === 'yesno'
        // An explicit choice: nothing is assumed until you decide.
        ? <Select {...common} ref={inputRef as Ref<HTMLSelectElement>} value={String(value ?? '')} onChange={event => onChange(event.target.value)} className="min-h-11">
          <option value="">{model.required ? t('field.choice.empty') : t('field.choice.none')}</option>
          <option value="true">{t('field.yes')}</option>
          <option value="false">{t('field.no')}</option>
        </Select>
      : model.kind === 'choice'
        ? <>
          {(model.choices?.length ?? 0) > LONG && <Input type="search" disabled={disabled} aria-label={t('field.choice.filter', { label: model.label })} placeholder={t('field.choice.filterShort')} value={words} onChange={event => setWords(event.target.value)} className="min-h-11" />}
          <Select {...common} ref={inputRef as Ref<HTMLSelectElement>} value={String(value ?? '')} onChange={event => onChange(event.target.value)} className="min-h-11">
            <option value="">{t(model.required ? 'field.choice.empty' : 'field.choice.none')}</option>
            {model.choices?.filter(choice => choice.value === value || matches(choice.label, words)).map(choice => <option key={choice.value} value={choice.value}>{choice.label}</option>)}
          </Select>
        </>
        : <div className="flex min-w-0 items-center gap-2">
          <Input {...common} ref={inputRef as Ref<HTMLInputElement>} type={model.kind === 'instant' ? 'datetime-local' : 'text'} step={model.kind === 'instant' ? 'any' : undefined} inputMode={model.kind === 'text' || model.kind === 'instant' ? undefined : model.kind === 'integer' ? 'numeric' : 'decimal'} value={String(value ?? '')} onChange={event => onChange(event.target.value)} className={cn('min-h-11 min-w-0 flex-1', invalid && 'border-bad')} />
          {model.unit && <span id={unitId} className="shrink-0 text-sm text-muted">{model.unit}</span>}
        </div>}
    {invalid && <div id={errorId} className="flex flex-col gap-0.5">{errors.map(error => <p key={error.code} role="alert" className="text-sm text-bad">{error.message}</p>)}</div>}
  </div>;
}
