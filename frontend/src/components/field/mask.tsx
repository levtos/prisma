import { createContext, useContext, useEffect, useRef, type ComponentType, type ReactNode } from 'react';
import { t } from '@/i18n';
import { FieldControl } from './FieldControl';
import type { FieldErrors, FieldModel, FieldValue, FieldValues } from './model';

/**
 * The mask contract. The formal building block from Kaleido #33 does not exist
 * yet; this local mask follows the field model and can be replaced by providing
 * another component through `MaskProvider` without touching any caller.
 */
export interface MaskProps {
  fields: FieldModel[];
  values: FieldValues;
  errors: FieldErrors;
  onChange: (name: string, value: FieldValue) => void;
  /** Increment to move focus to the first field with an error. */
  focusErrorToken?: number;
  disabled?: boolean;
  children?: ReactNode;
}
export type MaskComponent = ComponentType<MaskProps>;

const MaskContext = createContext<MaskComponent | null>(null);
export const MaskProvider = MaskContext.Provider;
export function Mask(props: MaskProps) {
  const Custom = useContext(MaskContext);
  return Custom ? <Custom {...props} /> : <LocalMask {...props} />;
}

/** Local mask: fields in one column on a phone, two on wide areas, errors summarised first. */
export function LocalMask({ fields, values, errors, onChange, focusErrorToken = 0, disabled, children }: MaskProps) {
  const refs = useRef(new Map<string, HTMLInputElement | HTMLSelectElement | null>());
  const failed = fields.filter(field => errors[field.name]?.length);
  const focus = (name: string) => { const element = refs.current.get(name); element?.focus(); element?.scrollIntoView?.({ block: 'center' }); };
  useEffect(() => { if (focusErrorToken > 0 && failed[0]) focus(failed[0].name); }, [focusErrorToken]); // eslint-disable-line react-hooks/exhaustive-deps
  return <div className="space-y-4">
    {failed.length > 0 && <div role="alert" className="rounded-[var(--radius-md)] border border-bad/40 bg-bad/10 px-3 py-2.5 text-sm">
      <p className="font-medium text-fg">{t('field.summary.title', { count: failed.length })}</p>
      <ul className="mt-1 list-none space-y-0.5 p-0">{failed.map(field => <li key={field.name}>
        <button type="button" onClick={() => focus(field.name)} className="min-h-11 text-left text-bad underline underline-offset-2">{field.label}: {errors[field.name]![0]!.message}</button>
      </li>)}</ul>
    </div>}
    <div className="grid gap-4 md:grid-cols-2">
      {fields.map(field => <FieldControl key={field.name} model={field} value={values[field.name]} errors={errors[field.name]} disabled={disabled} onChange={value => onChange(field.name, value)} inputRef={element => { refs.current.set(field.name, element); }} />)}
    </div>
    {children}
  </div>;
}
